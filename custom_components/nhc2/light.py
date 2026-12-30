"""Support for NHC2 lights."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entities.color_action_light import Nhc2ColorActionLightEntity
from .entities.relay_action_light import Nhc2RelayActionLightEntity
from .entities.tunablewhite_action_light import Nhc2TunablewhiteActionLightEntity
from .entities.tunablewhiteandcolor_action_light import Nhc2TunablewhiteandcolorActionLightEntity
from .nhccoco.devices.color_action import CocoColorAction
from .nhccoco.devices.light_action import CocoLightAction
from .nhccoco.devices.dimmer_action import CocoDimmerAction
from .nhccoco.devices.tunablewhite_action import CocoTunablewhiteAction
from .nhccoco.devices.tunablewhiteandcolor_action import CocoTunablewhiteandcolorAction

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
    _LOGGER.info('Configuring lights')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = []
    device_instances += gateway.get_device_instances(CocoLightAction)
    device_instances += gateway.get_device_instances(CocoDimmerAction)

    _LOGGER.info('→ Found %s NHC Relay Actions (light) and Dimmer Actions', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2RelayActionLightEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoColorAction)
    _LOGGER.info('→ Found %s Color action', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2ColorActionLightEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoTunablewhiteAction)
    _LOGGER.info('→ Found %s Tunable white action', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2TunablewhiteActionLightEntity(device_instance, hub, gateway))

        async_add_entities(entities)

    device_instances = gateway.get_device_instances(CocoTunablewhiteandcolorAction)
    _LOGGER.info('→ Found %s Tunable white and color action', len(device_instances))
    if len(device_instances) > 0:
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2TunablewhiteandcolorActionLightEntity(device_instance, hub, gateway))

        async_add_entities(entities)
