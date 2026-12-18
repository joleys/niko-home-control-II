"""Live property streaming (FOR EVALUATION).

Covers the stream lease lifecycle in CocoStreamManager and how CoCo routes
stream data into the existing device change path.
"""
import json
import time

import pytest

from custom_components.nhc2.nhccoco.coco import CoCo
from custom_components.nhc2.nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter
from custom_components.nhc2.nhccoco.stream import CocoStreamManager

STREAM_ID = 'ha-nhc2-test-entry'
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


class FakePublishInfo:
    def wait_for_publish(self, timeout=None):
        return True


class FakeClient:
    """Records every MQTT call in order."""

    def __init__(self):
        self.calls = []

    def subscribe(self, topic, qos=0):
        self.calls.append(('subscribe', topic))

    def publish(self, topic, payload=None, qos=0, retain=False):
        self.calls.append(('publish', topic, payload, retain))
        return FakePublishInfo()

    def disconnect(self):
        """CoCo.__del__ calls this when a test gateway is garbage-collected."""

    @property
    def publishes(self):
        return [call for call in self.calls if call[0] == 'publish']


def make_manager(client, **kwargs):
    return CocoStreamManager(client, STREAM_ID, clock=lambda: NOW, **kwargs)


def published_message(call):
    return json.loads(call[2])


def test_topics_live_at_the_broker_root_not_under_the_profile():
    manager = make_manager(FakeClient())
    assert manager.data_topic == 'stream/data/' + STREAM_ID
    assert manager.control_topic == 'stream/control/' + STREAM_ID


def test_nothing_is_published_until_there_are_targets():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.stop()

    assert client.calls == [('subscribe', 'stream/data/' + STREAM_ID)]


def test_targets_are_subscribed_with_a_600_second_lease():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.stop()

    sub = client.publishes[0]
    assert sub[1] == 'stream/control/' + STREAM_ID
    assert sub[3] is True, 'the control message must be retained'
    assert published_message(sub) == {
        'stream_id': STREAM_ID,
        'stream_type': 'STREAM_SUB',
        'end_time': NOW + 600,
        'pub_on_sub': True,
        'devices': [{'device': CLAMP_UUID, 'property': 'ElectricalPower'}],
    }


def test_the_data_topic_is_subscribed_before_the_lease_is_published():
    """Data messages are not retained: listening late loses the publish-on-subscribe values."""
    client = FakeClient()
    manager = make_manager(client)
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.on_connected()
    manager.stop()

    assert client.calls[0] == ('subscribe', 'stream/data/' + STREAM_ID)
    assert published_message(client.calls[1])['stream_type'] == 'STREAM_SUB'


def test_an_unchanged_target_list_is_not_published_again():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.stop()

    subs = [c for c in client.publishes if c[2] and published_message(c)['stream_type'] == 'STREAM_SUB']
    assert len(subs) == 1


def test_a_reconnect_publishes_a_fresh_lease():
    client = FakeClient()
    clock = {'now': NOW}
    manager = CocoStreamManager(client, STREAM_ID, clock=lambda: clock['now'])
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.on_connected()
    manager.on_disconnected()
    clock['now'] += 1000
    manager.on_connected()
    manager.stop()

    end_times = [published_message(c)['end_time'] for c in client.publishes if c[2]
                 and published_message(c)['stream_type'] == 'STREAM_SUB']
    assert end_times == [NOW + 600, NOW + 1000 + 600]


def test_the_lease_is_renewed_before_it_expires():
    client = FakeClient()
    manager = CocoStreamManager(client, STREAM_ID, lease_seconds=1, renew_seconds=0.05)
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.on_connected()
    time.sleep(0.3)
    manager.stop()

    subs = [c for c in client.publishes if c[2] and published_message(c)['stream_type'] == 'STREAM_SUB']
    assert len(subs) >= 3


def test_no_renewal_while_disconnected():
    client = FakeClient()
    manager = CocoStreamManager(client, STREAM_ID, lease_seconds=1, renew_seconds=0.05)
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.on_connected()
    manager.on_disconnected()
    count = len(client.publishes)
    time.sleep(0.2)
    manager.stop()

    assert len(client.publishes) == count


def test_the_renewal_interval_must_be_shorter_than_the_lease():
    with pytest.raises(ValueError):
        CocoStreamManager(FakeClient(), STREAM_ID, lease_seconds=300, renew_seconds=300)


def test_stop_unsubscribes_and_clears_the_retained_control_message():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.stop()

    unsub, clear = client.publishes[-2:]
    assert published_message(unsub) == {'stream_id': STREAM_ID, 'stream_type': 'STREAM_UNSUB'}
    assert unsub[3] is True
    assert clear[1:] == ('stream/control/' + STREAM_ID, '', True)


def test_stop_without_a_subscription_publishes_nothing():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.stop()

    assert client.publishes == []


def test_an_empty_target_list_withdraws_the_subscription():
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.set_targets([])

    assert published_message(client.publishes[-1])['stream_type'] == 'STREAM_UNSUB'
    assert not manager.is_streamed(CLAMP_UUID)
    manager.stop()


def test_data_messages_are_parsed_and_malformed_ones_skipped():
    manager = make_manager(FakeClient())
    single = {'device': CLAMP_UUID, 'property': 'ElectricalPower', 'value': '412', 'timestamp': NOW}

    assert manager.handle_data(single) == [(CLAMP_UUID, 'ElectricalPower', '412')]
    assert manager.handle_data([single, {'device': CLAMP_UUID}, 'junk']) == [(CLAMP_UUID, 'ElectricalPower', '412')]


def test_streamable_properties_come_from_has_stream():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    assert sorted(clamp.streamable_properties) == [
        'ElectricalPower', 'ElectricalPower1', 'ElectricalPower2', 'ElectricalPower3']


def make_gateway(client, clamp):
    """A CoCo with only the state the streaming paths use (no MQTT connection, no threads)."""
    gateway = CoCo.__new__(CoCo)
    gateway._client = client
    gateway._stream = make_manager(client)
    gateway._device_instances = {clamp.uuid: clamp}
    gateway._device_control_buffer = {}
    return gateway


def test_gateway_streams_every_streamable_clamp_property():
    client = FakeClient()
    gateway = make_gateway(client, CocoElectricityClampCentralmeter(CLAMP_PAYLOAD))
    gateway._stream.on_connected()
    gateway._update_stream_targets()
    gateway._stream.stop()

    assert gateway.is_device_streamed(CLAMP_UUID)
    devices = published_message(client.publishes[0])['devices']
    assert {d['property'] for d in devices} == {
        'ElectricalPower', 'ElectricalPower1', 'ElectricalPower2', 'ElectricalPower3'}


def test_stream_data_updates_the_device_and_notifies_its_entities():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(FakeClient(), clamp)
    notified = []
    clamp.after_change_callbacks.append(lambda: notified.append(clamp.electrical_power1))

    gateway._process_stream_data(gateway._stream.data_topic, json.dumps(
        {'device': CLAMP_UUID, 'property': 'ElectricalPower1', 'value': '123.5', 'timestamp': NOW}))

    assert clamp.electrical_power1 == 123.5
    assert notified == [123.5]


def test_stream_data_for_unknown_devices_and_bad_json_is_ignored():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(FakeClient(), clamp)

    gateway._process_stream_data('stream/data/x', b'')
    gateway._process_stream_data('stream/data/x', json.dumps(
        {'device': 'someone-else', 'property': 'ElectricalPower', 'value': '1'}))

    assert clamp.electrical_power == 566.0


def test_a_streamed_clamp_does_not_enable_report_instant_usage():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(FakeClient(), clamp)
    gateway._update_stream_targets()

    clamp.enable_report_instant_usage(gateway)

    assert gateway._device_control_buffer == {}
    gateway._stream.stop()


def test_without_streaming_report_instant_usage_is_enabled_as_before():
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    gateway = make_gateway(FakeClient(), clamp)
    gateway._stream = None
    gateway._device_control_buffer_size = 10
    gateway._device_control_buffer_command_size = 10
    gateway._device_control_buffer_command_count = 0

    clamp.enable_report_instant_usage(gateway)

    assert gateway._device_control_buffer == {CLAMP_UUID: {'ReportInstantUsage': 'True'}}


def test_nothing_is_published_after_stop():
    """A renewal, reconnect or target change after unload must not re-arm the stream."""
    client = FakeClient()
    manager = make_manager(client)
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.stop()
    count = len(client.calls)

    manager._publish_subscribe()  # what a renewal that already passed Event.wait() does
    manager.on_connected()
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower1')])
    manager.stop()

    assert len(client.calls) == count


def test_stop_waits_for_a_running_renewal_before_unsubscribing():
    """The unsubscribe and the retained clear are always the last control messages."""
    client = FakeClient()
    manager = CocoStreamManager(client, STREAM_ID, lease_seconds=1, renew_seconds=0.001)
    manager.set_targets([(CLAMP_UUID, 'ElectricalPower')])
    manager.on_connected()
    time.sleep(0.05)
    manager.stop()
    time.sleep(0.05)

    unsub, clear = client.publishes[-2:]
    assert published_message(unsub)['stream_type'] == 'STREAM_UNSUB'
    assert clear[2] == ''
    assert not manager._renew_thread.is_alive()


def test_stream_only_properties_exist_before_entity_discovery():
    """ElectricalPower1-3 are HasStatus "false": without seeding, their sensors would be skipped."""
    clamp = CocoElectricityClampCentralmeter(CLAMP_PAYLOAD)
    assert not clamp.supports_electrical_power1

    gateway = make_gateway(FakeClient(), clamp)
    gateway._update_stream_targets()

    assert clamp.supports_electrical_power1 and clamp.supports_electrical_power2 and clamp.supports_electrical_power3
    assert clamp.electrical_power1 is None, 'unknown until the first stream value arrives'
    assert clamp.electrical_power == 566.0, 'an existing value is kept'
    gateway._stream.stop()
