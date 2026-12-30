"""Support for NHC2 locks."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.accesscontrol_action_lock import Nhc2AccesscontrolActionLockEntity
from .entities.bellbutton_action_lock import Nhc2BellbuttonActionLockEntity
from .nhccoco.devices.accesscontrol_action import CocoAccesscontrolAction
from .nhccoco.devices.bellbutton_action import CocoBellbuttonAction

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
    _LOGGER.info('Configuring locks')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoAccesscontrolAction)
    _LOGGER.info('→ Found %s NHC Access Control Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            if(device_instance.supports_doorlock):
                entities.append(Nhc2AccesscontrolActionLockEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoBellbuttonAction)
    _LOGGER.info('→ Found %s NHC BellButton Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2BellbuttonActionLockEntity(device_instance, hub, gateway))

        async_add_entities(entities)
