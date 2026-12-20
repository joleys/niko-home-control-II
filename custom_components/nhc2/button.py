"""Support for NHC2 buttons."""
import logging

from .nhccoco.coco import CoCo

from .entities.alloff_action_button import Nhc2AlloffActionButtonEntity
from .entities.comfort_action_button import Nhc2ComfortActionButtonEntity
from .entities.electricalheating_action_button import Nhc2ElectricalHeatingActionButtonEntity
from .entities.electricity_clamp_centralmeter_start_stream import Nhc2ElectricityClampCentralmeterStartStreamEntity
from .nhccoco.devices.alloff_action import CocoAlloffAction
from .nhccoco.devices.comfort_action import CocoComfortAction
from .nhccoco.devices.electricalheating_action import CocoElectricalheatingAction
from .nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter

from .const import KEY_GATEWAY

from .hub import async_get_hub

KEY_ENTITY = 'nhc2_buttons'

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    _LOGGER.info('Configuring buttons')

    hass.data.setdefault(KEY_ENTITY, {})[config_entry.entry_id] = []

    gateway: CoCo = hass.data[KEY_GATEWAY][config_entry.entry_id]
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

    # FOR EVALUATION: only with the live streaming option on, since only then are stream values read.
    if gateway.streaming_enabled:
        device_instances = [device for device in gateway.get_device_instances(CocoElectricityClampCentralmeter)
                            if device.streamable_properties]
        _LOGGER.info('→ Found %s NHC Electricity Clamps that can be streamed', len(device_instances))
        if len(device_instances) > 0:
            entities = []
            for device_instance in device_instances:
                entities.append(Nhc2ElectricityClampCentralmeterStartStreamEntity(device_instance, hub, gateway))

            async_add_entities(entities)
