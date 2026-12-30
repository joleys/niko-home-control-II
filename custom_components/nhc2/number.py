"""Support for NHC2 numbers."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.generic_chargingstation_target_distance import Nhc2GenericChargingstationTargetDistanceEntity
from .entities.generic_domestichotwaterunit_domestic_hot_water_temperature import \
    Nhc2GenericDomestichotwaterunitDomesticHotWaterTemperatureEntity
from .nhccoco.devices.generic_chargingstation import CocoGenericChargingstation
from .nhccoco.devices.generic_domestichotwaterunit import CocoGenericDomestichotwaterunit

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
    _LOGGER.info('Configuring numbers')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoGenericDomestichotwaterunit)
    _LOGGER.info('→ Found %s Generic Warm Water Implementation', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(
                Nhc2GenericDomestichotwaterunitDomesticHotWaterTemperatureEntity(device_instance, hub, gateway)
            )

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoGenericChargingstation)
    _LOGGER.info('→ Found %s Generic Chargingstation Implementation', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            if device_instance.supports_target_distance:
                entities.append(Nhc2GenericChargingstationTargetDistanceEntity(device_instance, hub, gateway))

        async_add_entities(entities)
