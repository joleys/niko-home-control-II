"""Support for NHC2 Thermostats."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.generic_hvac_climate import Nhc2GenericHvacClimateEntity
from .entities.hvacthermostat_hvac_climate import Nhc2HvacthermostatHvacClimateEntity
from .entities.thermostat_hvac_climate import Nhc2ThermostatHvacClimateEntity
from .entities.thermostat_thermostat_climate import Nhc2ThermostatThermostatClimateEntity
from .entities.nhcthermostatv2_thermostatpanel_climate import Nhc2Nhcthermostatv2ThermostatpanelClimateEntity
from .entities.virtual_hvac_climate import Nhc2VirtualHvacClimateEntity
from .nhccoco.devices.generic_hvac import CocoGenericHvac
from .nhccoco.devices.hvacthermostat_hvac import CocoHvacthermostatHvac
from .nhccoco.devices.nhcthermostatv2_thermostatpanel import CocoNhcthermostatv2Thermostatpanel
from .nhccoco.devices.thermostat_hvac import CocoThermostatHvac
from .nhccoco.devices.thermostat_thermostat import CocoThermostatThermostat
from .nhccoco.devices.touchswitch_hvac import CocoTouchswitchHvac
from .nhccoco.devices.virtual_hvac import CocoVirtualHvac
from .nhccoco.devices.virtual_thermostat import CocoVirtualThermostat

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
    _LOGGER.info('Configuring climates')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoThermostatHvac)
    _LOGGER.info('→ Found %s NHC Thermostat (thermostat, touchswitch)', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2ThermostatHvacClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoHvacthermostatHvac)
    _LOGGER.info('→ Found %s NHC HVAC Thermostats', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2HvacthermostatHvacClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoThermostatThermostat)
    device_instances += gateway.get_device_instances(CocoVirtualThermostat)
    _LOGGER.info('→ Found %s NHC Touch Switch, Virtual Thermostat', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2ThermostatThermostatClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoNhcthermostatv2Thermostatpanel)
    _LOGGER.info('→ Found %s NHC Thermostat (v2)', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2Nhcthermostatv2ThermostatpanelClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoGenericHvac)
    _LOGGER.info('→ Found %s Generic Heating/Cooling Implementations', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2GenericHvacClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoVirtualHvac)
    _LOGGER.info('→ Found %s NHC Virtual Thermostats', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2VirtualHvacClimateEntity(device_instance, hub, gateway))

        async_add_entities(entities)
