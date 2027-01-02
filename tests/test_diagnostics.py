"""The diagnostics download: what is in it, and above all what is not."""
import asyncio
import json
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest

from custom_components.nhc2.diagnostics import (
    Anonymizer,
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
    mask_name,
)
from custom_components.nhc2.nhccoco import coco as coco_module
from custom_components.nhc2.nhccoco.activity import MAX_EVENTS, ActivityLog

LIGHT = '11111111-aaaa-4aaa-8aaa-111111111111'
UNKNOWN = '22222222-bbbb-4bbb-8bbb-222222222222'
PANEL = '33333333-cccc-4ccc-8ccc-333333333333'
BROKEN = '44444444-dddd-4ddd-8ddd-444444444444'
CLAMP = '55555555-eeee-4eee-8eee-555555555555'
LOCATION = '66666666-ffff-4fff-8fff-666666666666'
TOKEN = jwt.encode({'exp': 1_800_000_000}, 'a-secret-that-is-long-enough-for-hs256')


def device(uuid, model, type_, name, **extra):
    return {
        'Uuid': uuid, 'Identifier': uuid.replace('-4', '-5', 1), 'Model': model, 'Type': type_, 'Name': name,
        'Technology': 'nikohomecontrol', 'Online': 'True', 'Traits': [{'MacAddress': '00:11:22:AA:BB:CC'}],
        'Parameters': [{'LocationName': 'Slaapkamer Emma'}, {'LocationId': LOCATION}], 'Properties': [], **extra,
    }


DEVICES = [
    device(LIGHT, 'light', 'action', 'Bureaulamp Emma', Properties=[{'Status': 'Off'}],
           PropertyDefinitions=[{'Status': {'CanControl': 'true', 'Description': 'Choice(On,Off)'}}]),
    device(UNKNOWN, 'generic', 'futuredevice', 'futuredevice', Properties=[{'IpAddress': '3232235777'}],
           PropertyDefinitions=[{'IpAddress': {'HasStatus': 'true', 'Description': 'Text'}}]),
    device(PANEL, 'pushbuttonx1', 'panel', 'Knop gang'),
    {key: value for key, value in device(BROKEN, 'light', 'action', 'Defect').items() if key != 'Identifier'},
    device(CLAMP, 'electricity-clamp', 'centralmeter', 'Zonnepanelen',
           Properties=[{'ReportInstantUsage': 'True'}],
           PropertyDefinitions=[{'ElectricalPower': {'HasStream': 'true', 'Description': 'Range(0,1,1)'}}]),
]


@pytest.fixture
def client():
    return MagicMock()


@pytest.fixture
def gateway(client):
    with patch.object(coco_module.NHCMQTTClient, 'create', return_value=client):
        coco = coco_module.CoCo('nhc2.local', 'hobby', TOKEN, listen_to_streams=True)
    coco.set_devices_list_callback(lambda: None)
    try:
        with patch.object(coco, '_start_stream_manager'), patch.object(coco._stream, '_ensure_watchdog'):
            coco.connect()
            client.on_connect(client, None, None, 0)
            send(client, 'control/devices/rsp', 'devices.list', DEVICES)
            yield coco
    finally:
        coco.disconnect()


@pytest.fixture
def entry(gateway):
    return SimpleNamespace(
        data={'host': '192.168.1.50', 'username': 'hobby', 'password': TOKEN, 'port': 8884},
        options={'enable_streaming': True, 'video_door_station_password': 'front-door'},
        runtime_data=SimpleNamespace(gateway=gateway),
    )


def send(client, topic, method, devices):
    payload = json.dumps({'Method': method, 'Params': [{'Devices': devices}]})
    client.on_message(client, None, SimpleNamespace(topic=f'hobby/{topic}', payload=payload))


def download(entry, uuid=None):
    if uuid is None:
        result = asyncio.run(async_get_config_entry_diagnostics(None, entry))
    else:
        registry_device = SimpleNamespace(identifiers={('nhc2', uuid)})
        result = asyncio.run(async_get_device_diagnostics(None, entry, registry_device))
    # It has to survive the trip to the file
    return json.loads(json.dumps(result))


def test_every_device_is_listed_with_what_happened_to_it(entry):
    devices = download(entry)['devices']

    assert [(d['status'], d['class']) for d in devices] == [
        ('supported', 'CocoLightAction'),
        ('unsupported', 'CocoGenericFuturedevice'),
        ('skipped', 'CocoPushbuttonx1Panel'),
        ('failed', 'CocoLightAction'),
        ('supported', 'CocoElectricityClampCentralmeter'),
    ]
    assert devices[3]['error'] == "KeyError: 'Identifier'"
    # What is needed to add support for a device
    assert devices[1]['description']['PropertyDefinitions'] == DEVICES[1]['PropertyDefinitions']


def test_a_device_without_a_model_is_reported_and_does_not_stop_the_rest(gateway, client, entry):
    incomplete = {'Uuid': PANEL, 'Name': 'Knop'}
    send(client, 'control/devices/evt', 'devices.added', [incomplete, DEVICES[0]])

    assert gateway.device_records[PANEL]['error'] == "KeyError: 'Model'"
    assert gateway.device_records[LIGHT]['status'] == 'supported'


def test_no_personal_data_in_the_download(client, entry):
    send(client, 'control/devices/evt', 'devices.changed', [{'Uuid': LIGHT, 'Name': 'Bureaulamp Emma'}])

    text = json.dumps(download(entry))

    for secret in ('Emma', 'Bureaulamp', 'Zonnepanelen', 'Slaapkamer', '00:11:22', '3232235777', '192.168.1.50',
                   'nhc2.local', 'front-door', TOKEN, LIGHT, UNKNOWN, PANEL, BROKEN, CLAMP, LOCATION):
        assert secret.lower() not in text.lower()
    assert 'Bur*****' in text
    assert 'Sla*****' in text


@pytest.mark.parametrize(('name', 'masked'), [
    ('Slaapkamer Emma', 'Sla*****'), ('Keuken', 'Keu*****'), ('Emma', 'E*****'), (' ', ''),
])
def test_mask_name(name, masked):
    assert mask_name(name) == masked


def test_anonymizer_handles_ids_and_addresses_inside_texts():
    anonymizer = Anonymizer([LIGHT])

    assert anonymizer.clean({
        'stream_id': f'ha-{LIGHT.upper()}', 'error': 'no answer from 192.168.1.50 (00-11-22-aa-bb-cc)',
        'Version': '2.28.2.677', 'Uuid': 'not-a-uuid', 'Name': '', 'ButtonName01': 'Lamp Emma', 'Count': 3,
    }) == {
        'stream_id': 'ha-device-1', 'error': 'no answer from **REDACTED** (**REDACTED**)',
        'Version': '2.28.2.677', 'Uuid': 'id-1', 'Name': '', 'ButtonName01': 'Lam*****', 'Count': 3,
    }


def test_entry_and_connection(client, entry):
    result = download(entry)
    assert result['entry'] == {
        'profile': 'hobby', 'port': 8884, 'token_expires': '2027-01-15T08:00:00+00:00',
        'options': {'enable_streaming': True},
    }
    assert result['connection']['connected']
    assert result['controller'] == {'nhc_version': None, 'coco_image': None}

    versions = {'Method': 'systeminfo.publish', 'Params': [
        {'SystemInfo': [{'SWversions': [{'NhcVersion': '2.28.2.677'}, {'CocoImage': '2.28.2'}]}]}]}
    client.on_message(client, None, SimpleNamespace(topic='hobby/system/rsp', payload=json.dumps(versions)))
    # A lost connection is followed by refused reconnects
    client.on_disconnect(client, None, 7)
    lost_at = entry.runtime_data.gateway.activity.connection()['last_disconnect']
    client.on_disconnect(client, None, 5)

    result = download(entry)
    assert result['controller'] == {'nhc_version': '2.28.2.677', 'coco_image': '2.28.2'}
    assert result['connection'] | {'last_message_received': None} == {
        'connected': False, 'connected_since': None, 'reconnects': 0, 'last_disconnect': lost_at,
        'last_message_received': None,
    }


def test_an_entry_of_a_touch_profile(entry):
    entry.data |= {'username': 'jan@example.com', 'password': 'geheim'}

    result = download(entry)

    assert result['entry']['profile'] == 'touch'
    assert result['entry']['token_expires'] is None
    assert 'jan@' not in json.dumps(result) and 'geheim' not in json.dumps(result)


def test_events_and_commands_are_remembered(gateway, client, entry):
    send(client, 'control/devices/evt', 'devices.status', [{'Uuid': LIGHT, 'Properties': [{'Status': 'On'}]}])
    gateway.activity.command({'Method': 'devices.control', 'Params': [{'Devices': [{'Uuid': LIGHT}]}]})

    result = download(entry)

    assert result['recent_events'][-1]['message']['Params'] == [
        {'Devices': [{'Uuid': 'device-1', 'Properties': [{'Status': 'On'}]}]}]
    assert result['recent_commands'][-1]['message']['Method'] == 'devices.control'
    # The description is from the devices list, "now" is current
    assert result['devices'][0]['description']['Properties'] == [{'Status': 'Off'}]
    assert result['devices'][0]['now'] == {'online': True, 'properties': {'Status': 'On'}}


def test_published_commands_are_recorded(gateway, client):
    published = threading.Event()
    client.publish.side_effect = lambda *args: published.set()

    gateway.add_device_control(LIGHT, 'Status', 'On')
    assert published.wait(5)

    assert gateway.activity.recent()[1][0]['message']['Params'] == [
        {'Devices': [{'Uuid': LIGHT, 'Properties': [{'Status': 'On'}]}]}]


def test_the_log_keeps_only_the_last_events():
    log = ActivityLog()
    for number in range(MAX_EVENTS + 5):
        log.event({'number': number})

    events, _ = log.recent()
    assert [event['message']['number'] for event in events] == list(range(5, MAX_EVENTS + 5))


def test_live_streams(gateway, client, entry):
    subscription = {
        'stream_id': f'ha-{CLAMP}', 'stream_type': 'STREAM_SUB', 'end_time': 0,
        'devices': [{'device': CLAMP, 'property': 'ElectricalPower'}],
    }
    client.on_message(client, None, SimpleNamespace(
        topic=f'stream/control/ha-{CLAMP}', payload=json.dumps(subscription)))

    streams = download(entry)['live_streams']

    assert streams['measuring_channels_in_use'] == 1
    assert streams['streams'] == [{
        'stream_id': 'ha-device-5', 'started_by': 'integration', 'end_time': 0,
        'devices': [{'device': 'device-5', 'property': 'ElectricalPower'}],
    }]
    assert streams['devices'][0]['device'] == 'device-5'
    assert streams['devices'][0]['streamed']


def test_an_unanswered_stream_is_visible_until_a_value_arrives(gateway, client, entry):
    gateway._stream.expect_values(CLAMP)
    assert download(entry)['live_streams']['devices'][0]['waiting_for_first_value']

    gateway._stream._start_timeout_seconds = 0
    gateway._stream.check_unanswered()
    assert download(entry)['live_streams']['devices'][0]['own_stream_unanswered']

    client.on_message(client, None, SimpleNamespace(topic='stream/data/x', payload=json.dumps(
        {'device': CLAMP, 'property': 'ElectricalPower', 'value': '1'})))
    assert not download(entry)['live_streams']['devices'][0]['own_stream_unanswered']


def test_download_of_one_device(client, entry):
    send(client, 'control/devices/evt', 'devices.status', [
        {'Uuid': LIGHT, 'Properties': [{'Status': 'On'}]}, {'Uuid': CLAMP, 'Properties': [{'ElectricalPower': '1'}]}])
    send(client, 'control/devices/evt', 'devices.status', [{'Uuid': LIGHT, 'Properties': [{'Status': 'Off'}]}])

    result = download(entry, CLAMP)

    assert result['entry']['options'] == {'enable_streaming': True}
    # The same label as in the full download
    assert [d['device'] for d in result['devices']] == ['device-5']
    assert [e['message']['Params'] for e in result['recent_events']] == [
        [{'Devices': [{'Uuid': 'device-5', 'Properties': [{'ElectricalPower': '1'}]}]}]]
    assert download(entry, LIGHT)['live_streams']['devices'] == []


def test_the_controller_device_gives_the_full_download(entry):
    assert len(download(entry, 'hobby')['devices']) == len(DEVICES)


def test_without_live_streaming(gateway, entry):
    gateway._stream = None

    assert download(entry)['live_streams'] is None
    assert download(entry, LIGHT)['live_streams'] is None


def test_a_new_devices_list_and_removals_update_the_devices(gateway, client):
    send(client, 'control/devices/evt', 'devices.removed', [{'Uuid': UNKNOWN}])
    assert UNKNOWN not in gateway.device_records

    send(client, 'control/devices/evt', 'devices.added', [DEVICES[1]])
    assert gateway.device_records[UNKNOWN]['status'] == 'unsupported'
    assert LIGHT in gateway.device_records

    send(client, 'control/devices/rsp', 'devices.list', [DEVICES[0]])
    assert list(gateway.device_records) == [LIGHT]
