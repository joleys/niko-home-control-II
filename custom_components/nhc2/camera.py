"""Support for NHC2 Camera's."""
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_VIDEO_DOOR_STATION_PASSWORD, DEFAULT_VIDEO_DOOR_STATION_PASSWORD
from .entities.robinsip_videodoorstation_camera import Nhc2RobinsipVideodoorstationCameraEntity
from .nhccoco.devices.robinsip_videodoorstation import CocoRobinsipVideodoorstation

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
    _LOGGER.info('Configuring cameras')

    gateway = config_entry.runtime_data.gateway
    hub = async_get_hub(hass, config_entry)

    device_instances = gateway.get_device_instances(CocoRobinsipVideodoorstation)
    _LOGGER.info('→ Found %s Robinsip Videodoorstations (undocumented)', len(device_instances))
    if len(device_instances) > 0:
        password = config_entry.options.get(CONF_VIDEO_DOOR_STATION_PASSWORD) or DEFAULT_VIDEO_DOOR_STATION_PASSWORD
        entities = []
        for device_instance in device_instances:
            entities.append(Nhc2RobinsipVideodoorstationCameraEntity(device_instance, hub, gateway, password))

        async_add_entities(entities)
