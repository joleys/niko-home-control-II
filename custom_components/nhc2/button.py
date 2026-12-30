"""Support for NHC2 buttons."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.alloff_action_button import Nhc2AlloffActionButtonEntity
from .entities.comfort_action_button import Nhc2ComfortActionButtonEntity
from .entities.electricalheating_action_button import Nhc2ElectricalHeatingActionButtonEntity
from .entities.electricity_clamp_centralmeter_start_stream import Nhc2ElectricityClampCentralmeterStartStreamEntity
from .nhccoco.devices.alloff_action import CocoAlloffAction
from .nhccoco.devices.comfort_action import CocoComfortAction
from .nhccoco.devices.electricalheating_action import CocoElectricalheatingAction
from .nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter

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
    _LOGGER.info('Configuring buttons')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoAlloffAction)
    _LOGGER.info('→ Found %s NHC Alloff Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2AlloffActionButtonEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoComfortAction)
    _LOGGER.info('→ Found %s NHC Mood Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2ComfortActionButtonEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoElectricalheatingAction)
    _LOGGER.info('→ Found %s Electricalheating Actions (undocumented)', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2ElectricalHeatingActionButtonEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    # Only with the live streaming option on, since only then are stream values read.
    if gateway.streaming_enabled:
        device_instances = [device for device in gateway.get_device_instances(CocoElectricityClampCentralmeter)
                            if device.streamable_properties]
        _LOGGER.info('→ Found %s NHC Electricity Clamps that can be streamed', len(device_instances))
        if len(device_instances) > 0:
            entities = []
            for device_instance in device_instances:
                entities.append(Nhc2ElectricityClampCentralmeterStartStreamEntity(device_instance, hub, gateway))

            async_add_entities(entities)
