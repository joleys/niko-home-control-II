"""Entities become unavailable when the connection to the controller is lost.

The devices were marked offline, but nobody told the entities: they kept showing their
last value. Metering clamps and the Energy Home even counted as online.
"""
from unittest.mock import MagicMock, patch

import pytest

from custom_components.nhc2.entity import NHCBaseEntity
from custom_components.nhc2.hub import Nhc2Hub
from custom_components.nhc2.nhccoco import coco as coco_module
from custom_components.nhc2.nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter
from custom_components.nhc2.nhccoco.devices.generic_energyhome import CocoGenericEnergyhome
from custom_components.nhc2.nhccoco.devices.light_action import CocoLightAction


def make_entity(device_class, online):
    device = device_class({
        'Uuid': 'uuid', 'Type': 'type', 'Technology': 'nikohomecontrol', 'Model': 'model',
        'Identifier': 'identifier', 'Name': 'Name', 'Online': online,
    })
    entity = NHCBaseEntity(device, Nhc2Hub('hobby', 'c0ffee1234'), MagicMock())
    entity.hass = MagicMock()
    entity.schedule_update_ha_state = MagicMock()
    device.after_change_callbacks.append(entity.on_change)
    return device, entity


@pytest.fixture
def gateway():
    client = MagicMock()
    with patch.object(coco_module.NHCMQTTClient, 'create', return_value=client):
        coco = coco_module.CoCo('nhc2.local', 'hobby', 'token')
        coco.connect()
        yield coco, client
        coco.disconnect()


@pytest.mark.parametrize(('device_class', 'online'), [
    (CocoLightAction, 'True'),
    # The controller reports these as offline although they work
    (CocoElectricityClampCentralmeter, 'False'),
    (CocoGenericEnergyhome, 'False'),
])
def test_a_lost_connection_makes_entities_unavailable(gateway, device_class, online):
    coco, client = gateway
    device, entity = make_entity(device_class, online)
    coco._device_instances['uuid'] = device
    assert entity._attr_available

    client.on_disconnect(client, None, 7)

    assert not entity._attr_available
    entity.schedule_update_ha_state.assert_called_once()


def test_disconnecting_on_purpose_does_not_update_entities(gateway):
    """On unload and shutdown the entities go away by themselves."""
    coco, client = gateway
    device, entity = make_entity(CocoLightAction, 'True')
    coco._device_instances['uuid'] = device

    coco.disconnect()
    client.on_disconnect(client, None, 0)

    entity.schedule_update_ha_state.assert_not_called()


def test_a_lost_connection_is_logged_once_and_so_is_its_return(gateway, caplog):
    coco, client = gateway
    caplog.set_level('INFO', logger=coco_module.__name__)

    client.on_connect(client, None, {}, 0)
    assert caplog.messages == []

    # Every failed reconnect can report a disconnect again
    for _ in range(3):
        client.on_disconnect(client, None, 7)
    assert caplog.messages == ['Connection to the controller at nhc2.local is lost, reconnecting']

    client.on_connect(client, None, {}, 0)
    assert caplog.messages[1:] == ['Connection to the controller at nhc2.local is restored']
    assert {record.levelname for record in caplog.records} == {'INFO'}

    # The next outage is reported again
    client.on_disconnect(client, None, 7)
    assert len(caplog.messages) == 3
