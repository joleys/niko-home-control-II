"""Support for NHC2 Alarm Control panel."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.alarms_action_alarm_control_panel import Nhc2AlarmsActionAlarmControlPanelEntity
from .nhccoco.devices.alarms_action import CocoAlarmsAction

from .data import Nhc2ConfigEntry

from .hub import async_get_hub

_LOGGER = logging.getLogger(__name__)

# No limit: values are pushed, and the gateway bundles the commands
PARALLEL_UPDATES = 0


async def async_setup_entry(
        hass: HomeAssistant,
        config_entry: Nhc2ConfigEntry,
        async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    _LOGGER.info('Configuring alarm control panels')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoAlarmsAction)
    _LOGGER.info('→ Found %s NHC Basic Alarm Actions or NHC Panic Mode Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2AlarmsActionAlarmControlPanelEntity(device_instance, hub, gateway))

        async_add_entities(entities)
