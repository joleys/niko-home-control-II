"""Support for NHC2 Fans."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.fan_action_fan import Nhc2FanActionFanEntity
from .entities.flux_fan_fan import Nhc2FluxFanFanEntity
from .entities.generic_fan_fan import Nhc2GenericFanFanEntity
from .nhccoco.devices.fan_action import CocoFanAction
from .nhccoco.devices.flux_fan import CocoFluxFan
from .nhccoco.devices.generic_fan import CocoGenericFan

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
    _LOGGER.info('Configuring fans')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoFanAction)
    _LOGGER.info('→ Found %s NHC Fan Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2FanActionFanEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoGenericFan)
    _LOGGER.info('→ Found %s Generic Ventilation Implementation', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2GenericFanFanEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoFluxFan)
    _LOGGER.info('→ Found %s Renson Flux Fans', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2FluxFanFanEntity(device_instance, hub, gateway))

        async_add_entities(entities)
