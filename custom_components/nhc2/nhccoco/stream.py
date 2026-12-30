"""Live property streams for Niko Home Control II.

The controller keeps its own, permanent stream subscriptions for metering
devices, for example::

    stream/control/<device uuid>-EnergyData   (retained, published by the controller or a Niko client)
    {"stream_id": "<device uuid>-EnergyData", "stream_type": "STREAM_SUB", "end_time": 0,
     "pub_on_sub": false, "devices": [{"device": "<uuid>", "property": "ElectricalPower1"}, ...]}

    stream/data/<device uuid>-EnergyData      (not retained, one property per message)
    {"device": "<uuid>", "property": "ElectricalPower3", "value": "32.000000", "timestamp": 1797601727}

This module only LISTENS to those streams. It never publishes on
``stream/control``: a stream id is shared by every client that uses it, so a
STREAM_SUB or STREAM_UNSUB of ours would change or stop the stream for the
controller, the touchscreen and the Niko app as well. It also costs no extra
measuring channel (the pool is six per controller).

Some controllers run no stream for a clamp at all. For those CoCo starts one of its
own (automatically, or with the "Start Live Stream" button): a (non-retained) STREAM_SUB
under an id of our own (``ha-<device uuid>``, see ``own_stream_id``), with an end_time,
so it never touches a controller stream and stops by itself when not renewed. A clamp
that a controller stream covers never gets one. This listener reads our stream like
any other, and ``expect_values`` lets it warn when the controller does not answer (not
authorized, or the six measuring channels are in use).

Because the stream is owned by someone else it can disappear. A device is
therefore only considered "streamed" while an active subscription covers it
AND its values keep arriving. When values stop, ``on_stale`` is called once so
the integration can fall back to ReportInstantUsage.

This module has no Home Assistant dependency; the MQTT client is injected.
"""
import json
import logging
import threading
import time

from .const import MQTT_TOPIC_STREAM_CONTROL, MQTT_TOPIC_STREAM_DATA, STREAM_TYPE_SUBSCRIBE, \
    STREAM_STALE_SECONDS, STREAM_WATCHDOG_SECONDS, STREAM_OWN_ID_PREFIX, STREAM_OWN_DURATION_SECONDS, \
    STREAM_START_TIMEOUT_SECONDS, STREAM_TYPE_UNSUBSCRIBE

_LOGGER = logging.getLogger(__name__)


class CocoStreamListener:
    """Reads controller-owned streams and tracks which devices they currently cover."""

    def __init__(self, client, on_stale=None, stale_seconds: float = STREAM_STALE_SECONDS,
                 watchdog_seconds: float = STREAM_WATCHDOG_SECONDS, clock=time.time,
                 start_timeout_seconds: float = STREAM_START_TIMEOUT_SECONDS):
        self._client = client
        self._on_stale = on_stale
        self._stale_seconds = stale_seconds
        self._watchdog_seconds = watchdog_seconds
        self._clock = clock
        self._start_timeout_seconds = start_timeout_seconds

        self._lock = threading.Lock()
        # Devices we act on (uuid set); stream data for any other device is ignored.
        self._tracked = set()
        # stream id -> set of (device uuid, property) from its active STREAM_SUB.
        self._subscriptions = {}
        # stream id -> end_time of its active STREAM_SUB (0: never ends).
        self._end_times = {}
        # device uuid -> time we last received a value, or first saw it covered (grace period).
        self._last_seen = {}
        # Devices for which on_stale was already called (reset when values return).
        self._stale_reported = set()
        # device uuid -> time we started a stream of our own and still wait for its first value.
        self._awaiting_values = {}
        # Devices whose stream we started but that never sent a value (until one arrives).
        self._unanswered = set()

        self._stop_event = threading.Event()
        self._watchdog_thread = None

    @property
    def subscribe_topics(self) -> list:
        # '+' matches exactly one level: the stream id.
        return [MQTT_TOPIC_STREAM_CONTROL + '+', MQTT_TOPIC_STREAM_DATA + '+']

    @staticmethod
    def handles(topic: str) -> bool:
        return topic.startswith(MQTT_TOPIC_STREAM_CONTROL) or topic.startswith(MQTT_TOPIC_STREAM_DATA)

    def set_tracked_devices(self, uuids) -> None:
        with self._lock:
            self._tracked = set(uuids)

    def on_connected(self) -> None:
        """Call from the MQTT on_connect callback (also after every reconnect).

        Retained control messages are delivered right after subscribing, so we learn
        the active subscriptions before the devices.list response is processed.
        """
        for topic in self.subscribe_topics:
            self._client.subscribe(topic, qos=1)
        self._ensure_watchdog()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._watchdog_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    def covered_properties(self, device_uuid: str) -> list:
        """Properties of this device that an active subscription streams (sorted)."""
        with self._lock:
            return sorted({prop for pairs in self._subscriptions.values()
                           for uuid, prop in pairs if uuid == device_uuid})

    def is_streamed(self, device_uuid: str) -> bool:
        """True while an active subscription covers the device and its values keep arriving."""
        with self._lock:
            return self._is_streamed_locked(device_uuid, self._clock())

    def handle_message(self, topic: str, raw_payload) -> list:
        """Process one stream message; returns (device uuid, property, value) updates to apply."""
        if topic.startswith(MQTT_TOPIC_STREAM_CONTROL):
            self._handle_control(topic[len(MQTT_TOPIC_STREAM_CONTROL):], raw_payload)
            return []
        if topic.startswith(MQTT_TOPIC_STREAM_DATA):
            return self._handle_data(raw_payload)
        return []

    def _handle_control(self, stream_id: str, raw_payload) -> None:
        payload = _parse_json(raw_payload)
        now = self._clock()
        with self._lock:
            if (isinstance(payload, dict) and payload.get('stream_type') == STREAM_TYPE_SUBSCRIBE
                    and _is_active(payload.get('end_time'), now)):
                pairs = {(item.get('device'), item.get('property'))
                         for item in payload.get('devices', []) if isinstance(item, dict)}
                pairs = {(uuid, prop) for uuid, prop in pairs if uuid and prop}
                self._subscriptions[stream_id] = pairs
                self._end_times[stream_id] = payload.get('end_time')
                for uuid, _ in pairs:
                    # Grace period: a newly covered device counts as streamed until it goes quiet.
                    self._last_seen.setdefault(uuid, now)
                _LOGGER.debug('Stream %s: active, %s device/property pair(s)', stream_id, len(pairs))
            else:
                # STREAM_UNSUB, an expired end_time, or an empty (cleared) retained message.
                self._end_times.pop(stream_id, None)
                if self._subscriptions.pop(stream_id, None) is not None:
                    _LOGGER.debug('Stream %s: no longer active', stream_id)

    def _handle_data(self, raw_payload) -> list:
        payload = _parse_json(raw_payload)
        items = payload if isinstance(payload, list) else [payload]
        now = self._clock()
        updates = []
        with self._lock:
            for item in items:
                if not isinstance(item, dict):
                    continue
                uuid, prop = item.get('device'), item.get('property')
                if not uuid or not prop or 'value' not in item:
                    continue
                if uuid not in self._tracked:
                    continue
                self._last_seen[uuid] = now
                self._stale_reported.discard(uuid)
                self._awaiting_values.pop(uuid, None)
                self._unanswered.discard(uuid)
                updates.append((uuid, prop, item['value']))
        return updates

    def _is_streamed_locked(self, device_uuid: str, now: float) -> bool:
        covered = any(uuid == device_uuid for pairs in self._subscriptions.values() for uuid, _ in pairs)
        last_seen = self._last_seen.get(device_uuid)
        return covered and last_seen is not None and now - last_seen <= self._stale_seconds

    @staticmethod
    def own_stream_id(device_uuid: str) -> str:
        """The id of the stream we start ourselves for a device (never a shared controller id)."""
        return STREAM_OWN_ID_PREFIX + device_uuid

    @staticmethod
    def is_own_stream(stream_id: str) -> bool:
        return stream_id.startswith(STREAM_OWN_ID_PREFIX)

    def controller_covers(self, device_uuid: str) -> bool:
        """True when an active stream that is not ours covers this device."""
        with self._lock:
            return any(uuid == device_uuid
                       for stream_id, pairs in self._active_locked().items() if not self.is_own_stream(stream_id)
                       for uuid, _ in pairs)

    def own_stream_active(self, device_uuid: str) -> bool:
        """True while our own subscription for this device is active (not expired, not stopped)."""
        with self._lock:
            return self.own_stream_id(device_uuid) in self._active_locked()

    def streamed_devices(self) -> set:
        """Devices covered by any active subscription (each uses a measuring channel)."""
        with self._lock:
            return {uuid for pairs in self._active_locked().values() for uuid, _ in pairs}

    def _active_locked(self) -> dict:
        """Subscriptions whose end_time has not passed since we received them."""
        now = self._clock()
        return {stream_id: pairs for stream_id, pairs in self._subscriptions.items()
                if _is_active(self._end_times.get(stream_id, 0), now)}

    def status(self) -> dict:
        """The active streams and the devices we read from them, for the diagnostics download."""
        now = self._clock()
        with self._lock:
            return {
                'streams': [{
                    'stream_id': stream_id,
                    'started_by': 'integration' if self.is_own_stream(stream_id) else 'controller',
                    'end_time': self._end_times.get(stream_id),
                    'devices': [{'device': uuid, 'property': prop} for uuid, prop in sorted(pairs)],
                } for stream_id, pairs in self._active_locked().items()],
                'devices': [{
                    'device': uuid,
                    'streamed': self._is_streamed_locked(uuid, now),
                    # Also set when a stream is first seen, before its first value
                    'seconds_since_last_value': round(now - self._last_seen[uuid])
                    if uuid in self._last_seen else None,
                    'waiting_for_first_value': uuid in self._awaiting_values,
                    'own_stream_unanswered': uuid in self._unanswered,
                } for uuid in sorted(self._tracked)],
            }

    def own_unsubscription(self, device_uuid: str) -> tuple:
        """Topic and payload of a STREAM_UNSUB for our own stream of this device."""
        stream_id = self.own_stream_id(device_uuid)
        return MQTT_TOPIC_STREAM_CONTROL + stream_id, json.dumps(
            {'stream_id': stream_id, 'stream_type': STREAM_TYPE_UNSUBSCRIBE})

    def own_subscription(self, device_uuid: str, properties) -> tuple:
        """Topic and payload of a STREAM_SUB for a stream of our own, ending after a set time."""
        stream_id = self.own_stream_id(device_uuid)
        payload = {
            'stream_id': stream_id,
            'stream_type': STREAM_TYPE_SUBSCRIBE,
            'end_time': int(self._clock()) + STREAM_OWN_DURATION_SECONDS,
            'pub_on_sub': True,
            'devices': [{'device': device_uuid, 'property': prop} for prop in properties],
        }
        return MQTT_TOPIC_STREAM_CONTROL + stream_id, json.dumps(payload)

    def expect_values(self, device_uuid: str) -> None:
        """We just started a stream for this device: warn if no value arrives in time."""
        with self._lock:
            self._awaiting_values[device_uuid] = self._clock()

    def check_unanswered(self) -> list:
        """Return devices whose stream we started but that sent no value in time (each once)."""
        now = self._clock()
        with self._lock:
            unanswered = [uuid for uuid, started in self._awaiting_values.items()
                          if now - started >= self._start_timeout_seconds]
            for uuid in unanswered:
                del self._awaiting_values[uuid]
                self._unanswered.add(uuid)
        return unanswered

    def check_stale(self) -> list:
        """Return tracked devices that just stopped being streamed (each reported once)."""
        now = self._clock()
        newly_stale = []
        with self._lock:
            for uuid in self._tracked:
                if uuid in self._stale_reported or uuid not in self._last_seen:
                    # Never streamed: ReportInstantUsage was never suppressed, nothing to fall back from.
                    continue
                if not self._is_streamed_locked(uuid, now):
                    self._stale_reported.add(uuid)
                    newly_stale.append(uuid)
        return newly_stale

    def _ensure_watchdog(self) -> None:
        if self._stop_event.is_set():
            return
        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            return
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop, name='nhc2-stream-watchdog',
                                                 daemon=True)
        self._watchdog_thread.start()

    def _watchdog_loop(self) -> None:
        while not self._stop_event.wait(self._watchdog_seconds):
            for uuid in self.check_unanswered():
                _LOGGER.warning('Started a live stream for %s, but no values arrived within %ss. The controller '
                                'may have refused it (MQTT 5 reports this as 0x87 Not authorized), or all six '
                                'measuring channels of the controller are in use.', uuid, self._start_timeout_seconds)
            for uuid in self.check_stale():
                _LOGGER.warning('No stream values for %s in %ss: clamps fall back to ReportInstantUsage, '
                                'the digital meter goes unavailable', uuid, self._stale_seconds)
                if self._on_stale is not None:
                    try:
                        self._on_stale(uuid)
                    except Exception:  # pylint: disable=broad-except
                        _LOGGER.exception('Stream fallback for %s failed', uuid)


def _parse_json(raw_payload):
    if not raw_payload:
        return None
    try:
        return json.loads(raw_payload)
    except ValueError:
        return None


def _is_active(end_time, now: float) -> bool:
    """end_time 0 means never expires; otherwise it is a Unix timestamp."""
    try:
        end_time = int(end_time)
    except (TypeError, ValueError):
        return False
    return end_time == 0 or end_time > now
