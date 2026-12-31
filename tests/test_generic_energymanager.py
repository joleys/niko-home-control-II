"""Energy manager (CocoGenericEnergymanager) and Easywave remotes, issues #329 and #353.

The device data are the devices.list entries reported in issue #353 (identifiers replaced).
"""
import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from custom_components.nhc2 import sensor, switch
from custom_components.nhc2.nhccoco import coco as coco_module
from custom_components.nhc2.nhccoco.devices.generic_energymanager import CocoGenericEnergymanager

MANAGER = '11111111-2222-4333-8444-555555555555'
REMOTE = '66666666-7777-4888-8999-000000000000'


def manager_payload():
    return {
        'Uuid': MANAGER, 'Identifier': 'identifier', 'Model': 'generic', 'Online': 'True', 'Name': 'energymanager',
        'Technology': 'nikohomecontrol', 'Type': 'energymanager', 'Traits': [], 'Parameters': [],
        'Properties': [{'Status': 'Idle'}, {'StatusReason': 'no devices to steer'}, {'Enabled': 'True'}],
        'PropertyDefinitions': [
            {'Status': {'HasStatus': 'true', 'CanControl': 'false', 'Description': 'Choice(Idle,Active,Error)'}},
            {'StatusReason': {'HasStatus': 'true', 'CanControl': 'false', 'Description': 'Text'}},
            {'Enabled': {'HasStatus': 'true', 'CanControl': 'true', 'Description': 'Boolean'}},
        ],
    }


def remote_payload(model='remotex1', type_='panel', technology='easywave'):
    return {
        'Uuid': REMOTE, 'Identifier': 'identifier', 'Model': model, 'Online': 'True', 'Name': 'Remote',
        'Technology': technology, 'Type': type_, 'Traits': [{'ProductId': '05-311'}],
        'Parameters': [{'ButtonMode01': 'ShortPress'}], 'Properties': [], 'PropertyDefinitions': [],
    }


@pytest.fixture
def gateway():
    with patch.object(coco_module.NHCMQTTClient, 'create', return_value=MagicMock()):
        coco = coco_module.CoCo('nhc2.local', 'hobby', 'token')
    try:
        yield coco
    finally:
        # Stops the thread that sends the commands
        coco.disconnect()


def load(gateway, *devices):
    gateway._process_devices_list({'Method': 'devices.list', 'Params': [{'Devices': list(devices)}]})


def entities_of(platform, gateway):
    gateway.add_device_control = MagicMock()
    entry = SimpleNamespace(runtime_data=SimpleNamespace(gateway=gateway))
    entities = []
    with patch.object(platform, 'async_get_hub', return_value=SimpleNamespace(device_id='hub')):
        asyncio.run(platform.async_setup_entry(MagicMock(), entry, entities.extend))
    return {entity.name: entity for entity in entities if entity._device.uuid == MANAGER}


def test_the_energy_manager_sensors(gateway):
    load(gateway, manager_payload())
    sensors = entities_of(sensor, gateway)

    assert set(sensors) == {'Status', 'Status Reason'}
    assert sensors['Status'].options == ['Idle', 'Active', 'Error']
    assert sensors['Status'].state == 'Idle'
    assert sensors['Status Reason'].state == 'no devices to steer'

    device = gateway.get_device_instances(CocoGenericEnergymanager)[0]
    device.on_change('topic', {'Properties': [{'Status': 'Active'}, {'StatusReason': ''}]})
    assert sensors['Status'].state == 'Active'
    assert sensors['Status Reason'].state is None


def test_the_energy_manager_can_be_switched(gateway):
    load(gateway, manager_payload())
    switches = entities_of(switch, gateway)

    assert set(switches) == {'Enabled'}
    enabled = switches['Enabled']
    assert enabled.is_on
    with patch.object(enabled, 'schedule_update_ha_state'):
        asyncio.run(enabled.async_turn_off())
        asyncio.run(enabled.async_turn_on())
    assert [call.args for call in gateway.add_device_control.call_args_list] == [
        (MANAGER, 'Enabled', 'False'), (MANAGER, 'Enabled', 'True'),
    ]


@pytest.mark.parametrize('model', ['remotex1', 'remotex4', 'remotex15'])
@pytest.mark.parametrize('type_, technology', [('panel', 'easywave'), ('easywavepanel', 'nikohomecontrol')])
def test_easywave_remotes_are_skipped_without_a_warning(gateway, model, type_, technology, caplog):
    with caplog.at_level(logging.WARNING):
        load(gateway, remote_payload(model, type_, technology))

    assert gateway.device_records[REMOTE]['status'] == 'skipped'
    assert not caplog.records
