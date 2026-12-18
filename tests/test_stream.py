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
