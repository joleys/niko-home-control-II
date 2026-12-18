"""Live property streaming for Niko Home Control II (FOR EVALUATION).

The controller can push high-frequency values (e.g. live electrical power) for
properties whose definition carries ``HasStream: "true"``. This replaces the
``ReportInstantUsage`` flag with an explicit, time-limited subscription:

1. Subscribe to ``stream/data/<stream_id>`` first: data messages are not
   retained, anything published before we listen is lost.
2. Publish a retained ``STREAM_SUB`` on ``stream/control/<stream_id>`` with the
   device/property pairs and an ``end_time`` (Unix seconds). The controller
   stops the stream by itself once ``end_time`` has passed.
3. Renew the lease (re-publish ``STREAM_SUB`` with a new ``end_time``) well
   before it expires: lease 600 s, renewal every 300 s.
4. On shutdown publish ``STREAM_UNSUB`` and clear the retained control topic,
   so the subscription is not re-armed later.

Constraints from the Motiv documentation:

* A stream id is shared by every client that uses it: a new ``STREAM_SUB`` on
  the same id replaces the list for everyone. We therefore use an id that is
  unique to this Home Assistant config entry and never touch other ids.
* Electricity/Battery Metering modules share a pool of six live measuring
  channels per controller, counted together with ``ReportInstantUsage``. A
  seventh subscription is accepted but silently delivers nothing.

This module has no Home Assistant dependency; the MQTT client is injected.
"""
import json
import logging
import threading
import time

from .const import MQTT_TOPIC_STREAM_CONTROL, MQTT_TOPIC_STREAM_DATA, STREAM_TYPE_SUBSCRIBE, \
    STREAM_TYPE_UNSUBSCRIBE, STREAM_LEASE_SECONDS, STREAM_RENEW_SECONDS

_LOGGER = logging.getLogger(__name__)

# How long we wait for the unsubscribe messages to leave the client on shutdown.
_PUBLISH_TIMEOUT_SECONDS = 2


class CocoStreamManager:
    """Owns one stream id: its subscription list, lease renewal and teardown."""

    def __init__(self, client, stream_id: str, lease_seconds: int = STREAM_LEASE_SECONDS,
                 renew_seconds: int = STREAM_RENEW_SECONDS, clock=time.time):
        if renew_seconds >= lease_seconds:
            raise ValueError('The renewal interval must be shorter than the lease')

        self._client = client
        self._stream_id = stream_id
        self._lease_seconds = lease_seconds
        self._renew_seconds = renew_seconds
        self._clock = clock

        self._lock = threading.Lock()
        # Serializes every publish on the control topic with shutdown, so no STREAM_SUB
        # can leave after stop() has unsubscribed and cleared the retained message.
        # Lock order: _publish_lock before _lock.
        self._publish_lock = threading.Lock()
        self._stopped = False
        # Sorted list of (device uuid, property) pairs we want streamed.
        self._targets = []
        self._connected = False
        # True once we published a STREAM_SUB that we have not withdrawn yet.
        self._subscribed = False

        self._stop_event = threading.Event()
        self._renew_thread = None

    @property
    def stream_id(self) -> str:
        return self._stream_id

    @property
    def data_topic(self) -> str:
        return MQTT_TOPIC_STREAM_DATA + self._stream_id

    @property
    def control_topic(self) -> str:
        return MQTT_TOPIC_STREAM_CONTROL + self._stream_id

    @property
    def targets(self) -> list:
        with self._lock:
            return list(self._targets)

    def is_streamed(self, device_uuid: str) -> bool:
        """True when at least one property of this device is part of our stream."""
        with self._lock:
            return any(uuid == device_uuid for uuid, _ in self._targets)

    def set_targets(self, pairs) -> None:
        """Set the device/property pairs to stream; (re)subscribes when the list changed."""
        new_targets = sorted(set(pairs))
        with self._lock:
            if new_targets == self._targets:
                return
            self._targets = new_targets
            connected = self._connected

        _LOGGER.info('Stream %s: %s device/property pair(s) selected', self._stream_id, len(new_targets))
        if connected:
            self._publish_current_state()

    def on_connected(self) -> None:
        """Call from the MQTT on_connect callback (also after every reconnect)."""
        with self._lock:
            if self._stopped:
                return
        # Listen before subscribing, otherwise the publish-on-subscribe values are lost.
        self._client.subscribe(self.data_topic, qos=1)
        with self._lock:
            self._connected = True
            has_targets = bool(self._targets)

        # Never trust a retained lease from a previous session: always send a fresh end_time.
        if has_targets:
            self._publish_subscribe()

        self._ensure_renew_thread()

    def on_disconnected(self) -> None:
        with self._lock:
            self._connected = False

    def handle_data(self, payload) -> list:
        """Parse a stream data message into a list of (device uuid, property, value) tuples.

        The documented format is one property per message::

            {"device": "<uuid>", "property": "ElectricalPower", "value": "412", "timestamp": 1718960511}

        A list of such objects is accepted as well, just in case.
        """
        items = payload if isinstance(payload, list) else [payload]
        updates = []
        for item in items:
            if not isinstance(item, dict):
                continue
            device = item.get('device')
            prop = item.get('property')
            if not device or not prop or 'value' not in item:
                _LOGGER.debug('Stream %s: ignoring malformed data message %s', self._stream_id, item)
                continue
            updates.append((device, prop, item['value']))
        return updates

    def stop(self) -> None:
        """Stop renewing and withdraw our subscription from the controller.

        Safe against a renewal that is already running: the publish lock makes it either
        finish before the unsubscribe or see the stopped flag and publish nothing.
        """
        self._stop_event.set()
        with self._publish_lock:
            with self._lock:
                if self._stopped:
                    return
                self._stopped = True
                was_subscribed = self._subscribed
                connected = self._connected
                self._subscribed = False

            if was_subscribed and connected:
                _LOGGER.debug('Stream %s: unsubscribing', self._stream_id)
                self._publish_and_wait(self.control_topic, json.dumps({
                    'stream_id': self._stream_id,
                    'stream_type': STREAM_TYPE_UNSUBSCRIBE,
                }), retain=True)
                # Clear the retained control message, otherwise the broker redelivers our
                # last message to the controller after it reconnects.
                self._publish_and_wait(self.control_topic, '', retain=True)
            # If we are not connected the lease simply runs out within STREAM_LEASE_SECONDS.

        # Drain the renewal worker (it can only be waiting on the event at this point).
        renew_thread = self._renew_thread
        if renew_thread is not None and renew_thread is not threading.current_thread():
            renew_thread.join(timeout=_PUBLISH_TIMEOUT_SECONDS)

    def _publish_current_state(self) -> None:
        with self._lock:
            has_targets = bool(self._targets)
            subscribed = self._subscribed
        if has_targets:
            self._publish_subscribe()
        elif subscribed:
            # Nothing left to stream (e.g. devices removed): withdraw the subscription.
            with self._publish_lock:
                with self._lock:
                    if self._stopped:
                        return
                    self._subscribed = False
                self._client.publish(self.control_topic, json.dumps({
                    'stream_id': self._stream_id,
                    'stream_type': STREAM_TYPE_UNSUBSCRIBE,
                }), qos=1, retain=True)

    def _build_subscribe_message(self) -> dict:
        with self._lock:
            targets = list(self._targets)
        return {
            'stream_id': self._stream_id,
            'stream_type': STREAM_TYPE_SUBSCRIBE,
            # end_time is a point in time, not a duration. Note: it is compared with the
            # controller's clock, so a large clock skew between HA and the controller
            # shortens (or lengthens) the effective lease.
            'end_time': int(self._clock()) + self._lease_seconds,
            # Get the current values immediately instead of waiting for the next change.
            'pub_on_sub': True,
            'devices': [{'device': uuid, 'property': prop} for uuid, prop in targets],
        }

    def _publish_subscribe(self) -> None:
        with self._publish_lock:
            with self._lock:
                if self._stopped:
                    # stop() already unsubscribed: never re-arm the stream afterwards.
                    return
                self._subscribed = True
            message = self._build_subscribe_message()
            _LOGGER.debug('Stream %s: subscribing until %s for %s pair(s)',
                          self._stream_id, message['end_time'], len(message['devices']))
            self._client.publish(self.control_topic, json.dumps(message), qos=1, retain=True)

    def _ensure_renew_thread(self) -> None:
        if self._stop_event.is_set():
            return
        if self._renew_thread is not None and self._renew_thread.is_alive():
            return
        self._renew_thread = threading.Thread(
            target=self._renew_loop, name=f'nhc2-stream-{self._stream_id}', daemon=True
        )
        self._renew_thread.start()

    def _renew_loop(self) -> None:
        # Event.wait returns True as soon as stop() is called, ending the loop.
        while not self._stop_event.wait(self._renew_seconds):
            with self._lock:
                should_renew = self._connected and bool(self._targets)
            if should_renew:
                try:
                    self._publish_subscribe()
                except Exception:  # pylint: disable=broad-except
                    # Keep the thread alive: the next renewal is still well within the lease.
                    _LOGGER.exception('Stream %s: lease renewal failed', self._stream_id)

    def _publish_and_wait(self, topic: str, payload: str, retain: bool) -> None:
        info = self._client.publish(topic, payload, qos=1, retain=retain)
        try:
            info.wait_for_publish(timeout=_PUBLISH_TIMEOUT_SECONDS)
        except Exception:  # pylint: disable=broad-except
            # Not fatal: worst case the lease expires by itself within STREAM_LEASE_SECONDS.
            _LOGGER.debug('Stream %s: could not confirm publish to %s', self._stream_id, topic)
