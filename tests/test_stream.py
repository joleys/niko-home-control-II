"""Live property streaming (FOR EVALUATION).

Covers CocoStreamListener (reading the controller's own streams, never
publishing) and how CoCo routes stream data into the existing device change path.
"""
import json
import time


from custom_components.nhc2.nhccoco.coco import CoCo
from custom_components.nhc2.nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter
from custom_components.nhc2.nhccoco.stream import CocoStreamListener

CLAMP_UUID = '64367fa8-7b66-4c4c-9a63-c7efcf8e3d78'
NOW = 1_800_000_000

# A 3-phase Electricity Metering module as it appears in a real devices.list.
CLAMP_PAYLOAD = {
    'Uuid': CLAMP_UUID,
    'Identifier': 'a7a0eaee-998e-4382-ab80-caa6ca220540',
    'Model': 'electricity-clamp',
    'Online': 'True',
    'Name': 'Elektriciteitsmeting',
    'Technology': 'nikohomecontrol',
    'Type': 'centralmeter',
    'Properties': [{'ElectricalPower': '566.000'}, {'ReportInstantUsage': 'False'}],
    'PropertyDefinitions': [
        {'ReportInstantUsage': {'HasStatus': 'true', 'CanControl': 'true', 'Description': 'Boolean'}},
        {'ElectricalPower2': {'HasStatus': 'false', 'CanControl': 'false', 'HasStream': 'true',
                              'Description': 'Range(-201326.000,201326.000,0.001)'}},
        {'ElectricalPower': {'HasStatus': 'true', 'CanControl': 'false', 'HasStream': 'true',
                             'Description': 'Range(-201326.000,201326.000,0.001)'}},
        {'ElectricalPower3': {'HasStatus': 'false', 'CanControl': 'false', 'HasStream': 'true',
                              'Description': 'Range(-201326.000,201326.000,0.001)'}},
        {'ElectricalEnergy': {'HasStatus': 'false', 'CanControl': 'false',
                              'Description': 'Range(-5461.000,5461.000,0.001)'}},
        {'ElectricalPower1': {'HasStatus': 'false', 'CanControl': 'false', 'HasStream': 'true',
                              'Description': 'Range(-201326.000,201326.000,0.001)'}},
    ],
}


STREAM_ID = CLAMP_UUID + '-EnergyData'
CONTROL_TOPIC = 'stream/control/' + STREAM_ID
DATA_TOPIC = 'stream/data/' + STREAM_ID

# Retained subscription as the controller publishes it (copied from a real controller).
CONTROLLER_SUB = json.dumps({
    'stream_id': STREAM_ID, 'stream_type': 'STREAM_SUB', 'end_time': 0, 'pub_on_sub': False,
    'devices': [{'device': CLAMP_UUID, 'property': p} for p in
                ['ElectricalEnergy', 'ElectricalPower3', 'ElectricalPower2', 'ElectricalPower1', 'ElectricalPower']],
})


def data(prop, value, device=CLAMP_UUID):
    return json.dumps({'device': device, 'property': prop, 'value': value, 'timestamp': NOW})


class FakeClient:
    """Records every MQTT call in order."""

    def __init__(self):
        self.calls = []

    def subscribe(self, topic, qos=0):
        self.calls.append(('subscribe', topic))

    def publish(self, topic, payload=None, qos=0, retain=False):
        self.calls.append(('publish', topic, payload, retain))

    def disconnect(self):
        """CoCo.__del__ calls this when a test gateway is garbage-collected."""


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


def make_listener(clock=None, on_stale=None):
    listener = CocoStreamListener(FakeClient(), on_stale=on_stale, clock=clock or Clock())
    listener.set_tracked_devices([CLAMP_UUID])
    return listener


def test_listener_subscribes_to_all_stream_topics_and_never_publishes():
    client = FakeClient()
    listener = CocoStreamListener(client, watchdog_seconds=3600)
    listener.on_connected()
    listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    listener.stop()

    assert client.calls == [('subscribe', 'stream/control/+'), ('subscribe', 'stream/data/+')]


def test_controller_subscription_reveals_covered_properties():
    listener = make_listener()
    listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)

    assert listener.covered_properties(CLAMP_UUID) == [
        'ElectricalEnergy', 'ElectricalPower', 'ElectricalPower1', 'ElectricalPower2', 'ElectricalPower3']


def test_data_for_tracked_devices_is_returned_and_others_ignored():
    listener = make_listener()

    assert listener.handle_message(DATA_TOPIC, data('ElectricalPower3', '32.000000')) == [
        (CLAMP_UUID, 'ElectricalPower3', '32.000000')]
    assert listener.handle_message('stream/data/other', data('ElectricalPower', '1', device='p1-meter')) == []
    assert listener.handle_message(DATA_TOPIC, b'') == []
    assert listener.handle_message(DATA_TOPIC, b'not json') == []


def test_a_device_is_streamed_only_while_covered_and_values_arrive():
    clock = Clock()
    listener = make_listener(clock)
    assert not listener.is_streamed(CLAMP_UUID), 'no subscription seen yet'

    listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    assert listener.is_streamed(CLAMP_UUID), 'grace period right after the subscription is seen'

    clock.now += 179
    listener.handle_message(DATA_TOPIC, data('ElectricalPower', '300'))
    clock.now += 179
    assert listener.is_streamed(CLAMP_UUID)

    clock.now += 2
    assert not listener.is_streamed(CLAMP_UUID), 'silent for more than 180 s'


def test_an_unsubscribed_or_cleared_stream_no_longer_covers_the_device():
    for payload in [json.dumps({'stream_id': STREAM_ID, 'stream_type': 'STREAM_UNSUB'}), b'']:
        listener = make_listener()
        listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
        listener.handle_message(CONTROL_TOPIC, payload)
        assert not listener.is_streamed(CLAMP_UUID)


def test_an_expired_subscription_does_not_count():
    listener = make_listener()
    expired = json.loads(CONTROLLER_SUB)
    expired['end_time'] = NOW - 1
    listener.handle_message(CONTROL_TOPIC, json.dumps(expired))

    assert not listener.is_streamed(CLAMP_UUID)


def test_a_silent_stream_is_reported_stale_once_and_again_after_recovery():
    clock = Clock()
    listener = make_listener(clock)
    listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)

    assert listener.check_stale() == []
    clock.now += 181
    assert listener.check_stale() == [CLAMP_UUID]
    assert listener.check_stale() == [], 'reported only once'

    listener.handle_message(DATA_TOPIC, data('ElectricalPower', '300'))
    assert listener.is_streamed(CLAMP_UUID)
    clock.now += 181
    assert listener.check_stale() == [CLAMP_UUID], 'reported again after values came back and stopped'


def test_a_device_never_streamed_is_never_reported_stale():
    clock = Clock()
    listener = make_listener(clock)
    clock.now += 1000
    assert listener.check_stale() == []


def test_the_watchdog_calls_the_fallback():
    stale = []
    clock = Clock()
    listener = CocoStreamListener(FakeClient(), on_stale=stale.append, clock=clock, watchdog_seconds=0.01)
    listener.set_tracked_devices([CLAMP_UUID])
    listener.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    clock.now += 181
    listener.on_connected()
    time.sleep(0.1)
    listener.stop()

    assert stale == [CLAMP_UUID]
    assert not listener._watchdog_thread.is_alive()


def test_streamable_properties_come_from_has_stream():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    assert sorted(clamp.streamable_properties) == [
        'ElectricalPower', 'ElectricalPower1', 'ElectricalPower2', 'ElectricalPower3']


def make_gateway(clamp, clock=None):
    """A CoCo with only the state the streaming paths use (no MQTT connection, no threads)."""
    gateway = CoCo.__new__(CoCo)
    gateway._client = FakeClient()
    gateway._stream = CocoStreamListener(gateway._client, on_stale=gateway._on_stream_stale,
                                         clock=clock or Clock())
    gateway._device_instances = {clamp.uuid: clamp}
    gateway._device_control_buffer = {}
    gateway._device_control_buffer_size = 10
    gateway._device_control_buffer_command_size = 10
    gateway._device_control_buffer_command_count = 0
    gateway._stream_channel_warned = set()
    return gateway


def test_stream_only_properties_exist_before_entity_discovery():
    """ElectricalPower1-3 are HasStatus "false": without this their sensors would be skipped."""
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    assert not clamp.supports_electrical_power1

    gateway = make_gateway(clamp)
    gateway._stream.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    gateway._update_stream_targets()

    assert clamp.supports_electrical_power1 and clamp.supports_electrical_power2 and clamp.supports_electrical_power3
    assert clamp.has_property('ElectricalEnergy'), 'covered by the controller although not flagged HasStream'
    assert clamp.electrical_power1 is None, 'unknown until the first stream value arrives'
    assert clamp.electrical_power == 566.0, 'an existing value is kept'


def test_stream_data_updates_the_device_and_notifies_its_entities():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._update_stream_targets()
    notified = []
    clamp.after_change_callbacks.append(lambda: notified.append(clamp.electrical_power3))

    gateway._process_stream_message(DATA_TOPIC, data('ElectricalPower3', '32.000000'))

    assert clamp.electrical_power3 == 32.0
    assert notified == [32.0]


def test_a_streamed_clamp_does_not_enable_report_instant_usage():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._stream.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    gateway._update_stream_targets()

    clamp.enable_report_instant_usage(gateway)

    assert gateway._device_control_buffer == {}


def test_a_clamp_without_controller_stream_still_enables_report_instant_usage():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._update_stream_targets()

    clamp.enable_report_instant_usage(gateway)

    assert gateway._device_control_buffer == {CLAMP_UUID: {'ReportInstantUsage': 'True'}}


def test_a_silent_stream_falls_back_to_report_instant_usage():
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)
    gateway._stream.handle_message(CONTROL_TOPIC, CONTROLLER_SUB)
    gateway._update_stream_targets()

    clock.now += 181
    for uuid in gateway._stream.check_stale():
        gateway._on_stream_stale(uuid)

    assert gateway._device_control_buffer == {CLAMP_UUID: {'ReportInstantUsage': 'True'}}


def test_without_streaming_report_instant_usage_is_enabled_as_before():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._stream = None

    clamp.enable_report_instant_usage(gateway)

    assert gateway._device_control_buffer == {CLAMP_UUID: {'ReportInstantUsage': 'True'}}


# --- Streams we start ourselves ("Start Live Stream" button) ---

OWN_STREAM_ID = 'ha-' + CLAMP_UUID


def test_start_stream_publishes_a_subscription_under_our_own_id():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)

    assert gateway.start_stream(clamp) is True

    [(kind, topic, payload, retain)] = gateway._client.calls
    assert (kind, topic, retain) == ('publish', 'stream/control/' + OWN_STREAM_ID, True), 'retained, as the API asks'
    payload = json.loads(payload)
    assert payload['stream_id'] == OWN_STREAM_ID, 'never the shared <uuid>-EnergyData id'
    assert payload['stream_type'] == 'STREAM_SUB'
    assert payload['pub_on_sub'] is True
    assert payload['end_time'] == NOW + 3600, 'stops by itself after an hour'
    assert payload['devices'] == [{'device': CLAMP_UUID, 'property': p} for p in
                                  ['ElectricalPower', 'ElectricalPower1', 'ElectricalPower2', 'ElectricalPower3']]


def test_start_stream_without_streamable_properties_sends_nothing():
    clamp = CocoElectricityClampCentralmeter({**CLAMP_PAYLOAD, 'PropertyDefinitions': []})
    gateway = make_gateway(clamp)

    assert gateway.start_stream(clamp) is False
    assert gateway._client.calls == []


def test_start_stream_with_streaming_off_sends_nothing():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._stream = None

    assert gateway.start_stream(clamp) is False
    assert gateway._client.calls == []


def test_values_of_our_own_stream_update_the_clamp():
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)
    gateway._update_stream_targets()
    gateway.start_stream(clamp)
    [(_, _, own_sub, _)] = gateway._client.calls

    # The broker hands our own subscription back to us on stream/control/+, then the values follow.
    gateway._process_stream_message('stream/control/' + OWN_STREAM_ID, own_sub)
    gateway._process_stream_message('stream/data/' + OWN_STREAM_ID, data('ElectricalPower2', '1306.000000'))

    assert clamp.electrical_power2 == 1306.0
    assert gateway.is_device_streamed(CLAMP_UUID)
    assert gateway._stream.check_unanswered() == []
    clock.now += 3600
    assert gateway._stream.check_unanswered() == [], 'values arrived, so no warning'


def test_a_stream_we_start_that_sends_nothing_is_reported_once():
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)
    gateway._update_stream_targets()
    gateway.start_stream(clamp)

    clock.now += 29
    assert gateway._stream.check_unanswered() == []
    clock.now += 1
    assert gateway._stream.check_unanswered() == [CLAMP_UUID]
    assert gateway._stream.check_unanswered() == [], 'reported once'


def test_an_expired_own_stream_no_longer_covers_the_clamp():
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)
    gateway._update_stream_targets()
    expired = json.dumps({'stream_id': OWN_STREAM_ID, 'stream_type': 'STREAM_SUB', 'end_time': NOW - 1,
                          'pub_on_sub': True, 'devices': [{'device': CLAMP_UUID, 'property': 'ElectricalPower1'}]})

    gateway._process_stream_message('stream/control/' + OWN_STREAM_ID, expired)

    assert gateway._stream.covered_properties(CLAMP_UUID) == []


# --- Starting and renewing our own streams automatically ---

def clamp_payload(uuid, report_instant_usage='False'):
    return {**CLAMP_PAYLOAD, 'Uuid': uuid,
            'Properties': [{'ElectricalPower': '0'}, {'ReportInstantUsage': report_instant_usage}]}


def make_multi_gateway(clamps, clock=None):
    gateway = make_gateway(clamps[0], clock)
    gateway._device_instances = {clamp.uuid: clamp for clamp in clamps}
    return gateway


def published(gateway):
    return [(topic, json.loads(payload) if payload else payload, retain)
            for kind, topic, payload, retain in gateway._client.calls if kind == 'publish']


def test_a_clamp_the_controller_streams_gets_no_stream_of_ours():
    """Jo's installation: the controller's <uuid>-EnergyData already covers the clamp."""
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._process_stream_message(CONTROL_TOPIC, CONTROLLER_SUB)

    gateway.manage_own_streams()

    assert published(gateway) == []
    assert gateway.start_stream(clamp) is False, 'the button does not double it either'
    assert published(gateway) == []


def test_a_clamp_without_controller_stream_gets_our_stream_and_it_is_renewed():
    """Roel's installation: no controller streams at all."""
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)

    gateway.manage_own_streams()
    [(topic, first, retain)] = published(gateway)
    assert (topic, retain) == ('stream/control/' + OWN_STREAM_ID, True)
    gateway._process_stream_message(topic, json.dumps(first))  # the broker hands it back

    clock.now += 1800
    gateway.manage_own_streams()
    [_, (topic, renewed, _)] = published(gateway)
    assert topic == 'stream/control/' + OWN_STREAM_ID, 'the same id: replaced, never a second stream'
    assert renewed['end_time'] == first['end_time'] + 1800


def test_our_stream_stops_when_the_controller_starts_its_own():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway.manage_own_streams()
    [(topic, own_sub, _)] = published(gateway)
    gateway._process_stream_message(topic, json.dumps(own_sub))
    gateway._process_stream_message(CONTROL_TOPIC, CONTROLLER_SUB)

    gateway.manage_own_streams()

    assert published(gateway)[1:] == [
        ('stream/control/' + OWN_STREAM_ID, {'stream_id': OWN_STREAM_ID, 'stream_type': 'STREAM_UNSUB'}, True),
        ('stream/control/' + OWN_STREAM_ID, None, True),
    ], 'unsubscribed, then the retained message cleared'
    assert all(topic.endswith(OWN_STREAM_ID) for topic, _, _ in published(gateway)), 'controller stream untouched'


def test_no_stream_is_started_when_all_six_channels_are_in_use():
    others = [CocoElectricityClampCentralmeter(clamp_payload('other-%s' % i, 'True')) for i in range(6)]
    clamp = CocoElectricityClampCentralmeter(clamp_payload(CLAMP_UUID))
    gateway = make_multi_gateway([clamp] + others)
    for other in others:
        # Each of the six already uses a channel (controller stream), so they get no stream of ours.
        gateway._process_stream_message('stream/control/%s-EnergyData' % other.uuid, json.dumps(
            {'stream_id': other.uuid + '-EnergyData', 'stream_type': 'STREAM_SUB', 'end_time': 0,
             'devices': [{'device': other.uuid, 'property': 'ElectricalPower'}]}))

    gateway.manage_own_streams()

    assert published(gateway) == []


def test_a_clamp_using_report_instant_usage_swaps_its_channel_for_a_stream():
    others = [CocoElectricityClampCentralmeter(clamp_payload('other-%s' % i, 'True')) for i in range(5)]
    clamp = CocoElectricityClampCentralmeter(clamp_payload(CLAMP_UUID, 'True'))
    gateway = make_multi_gateway([clamp] + others)
    for other in others:
        gateway._process_stream_message('stream/control/%s-EnergyData' % other.uuid, json.dumps(
            {'stream_id': other.uuid + '-EnergyData', 'stream_type': 'STREAM_SUB', 'end_time': 0,
             'devices': [{'device': other.uuid, 'property': 'ElectricalPower'}]}))

    gateway.manage_own_streams()

    assert [topic for topic, _, _ in published(gateway)] == ['stream/control/' + OWN_STREAM_ID]


def test_an_expired_own_stream_is_not_active_and_gets_restarted():
    clock = Clock()
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp, clock)
    gateway.manage_own_streams()
    [(topic, own_sub, _)] = published(gateway)
    gateway._process_stream_message(topic, json.dumps(own_sub))
    assert gateway._stream.own_stream_active(CLAMP_UUID)

    clock.now += 3600
    assert not gateway._stream.own_stream_active(CLAMP_UUID)
    gateway.manage_own_streams()
    assert len(published(gateway)) == 2


def test_the_manager_runs_after_connect_and_stops_on_disconnect(monkeypatch):
    import threading
    from custom_components.nhc2.nhccoco import coco as coco_module
    monkeypatch.setattr(coco_module, 'STREAM_AUTO_START_DELAY_SECONDS', 0.01)
    monkeypatch.setattr(coco_module, 'STREAM_OWN_RENEW_SECONDS', 3600)
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(clamp)
    gateway._stream_manager_thread = None
    gateway._stream_manager_wakeup = threading.Event()
    gateway._stream_manager_stop = threading.Event()

    gateway._start_stream_manager()
    deadline = time.time() + 2
    while not published(gateway) and time.time() < deadline:
        time.sleep(0.01)
    assert len(published(gateway)) == 1

    gateway._stream_manager_stop.set()
    gateway._stream_manager_wakeup.set()
    gateway._stream_manager_thread.join(timeout=2)
    assert not gateway._stream_manager_thread.is_alive()
    gateway._stream.stop()
