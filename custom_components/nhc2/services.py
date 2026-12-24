"""Service actions of the integration.

They are registered once, when the integration is set up, and not per controller:
registering them again for each config entry made the last one win.
"""
import logging

import voluptuous as vol

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, service

from .const import (
    ATTR_LIGHT_BRIGHTNESS,
    ATTR_LIGHT_COLOR,
    DOMAIN,
    KEY_STATISTICS_COORDINATOR,
    SERVICE_SET_LIGHT_BRIGHTNESS,
    SERVICE_SET_LIGHT_COLOR,
)

_LOGGER = logging.getLogger(__name__)

SERVICE_IMPORT_STATISTICS = "import_statistics"
ATTR_IMPORT_TYPE = "import_type"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"

IMPORT_STATISTICS_SCHEMA = vol.Schema({
    vol.Optional(ATTR_IMPORT_TYPE, default="recent"): vol.In(["recent", "longterm", "both"]),
    vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
})


async def async_import_statistics(call: ServiceCall) -> None:
    """Import statistics for one controller, or for all of them."""
    import_type = call.data[ATTR_IMPORT_TYPE]
    entries = call.hass.config_entries.async_loaded_entries(DOMAIN)

    if (entry_id := call.data.get(ATTR_CONFIG_ENTRY_ID)) is not None:
        entries = [entry for entry in entries if entry.entry_id == entry_id]

    if not entries:
        raise ServiceValidationError("No loaded Niko Home Control II controller to import statistics for")

    for entry in entries:
        coordinator = call.hass.data[KEY_STATISTICS_COORDINATOR][entry.entry_id]
        if import_type in ("both", "longterm"):
            await coordinator.async_import_longterm_data()
        if import_type in ("both", "recent"):
            await coordinator.async_import_recent_data()
        _LOGGER.info("Manual statistics import completed for %s (type: %s)", entry.title, import_type)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the service actions."""
    hass.services.async_register(
        DOMAIN, SERVICE_IMPORT_STATISTICS, async_import_statistics, schema=IMPORT_STATISTICS_SCHEMA
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_LIGHT_BRIGHTNESS,
        entity_domain=LIGHT_DOMAIN,
        schema={vol.Required(ATTR_LIGHT_BRIGHTNESS): vol.Range(0, 100)},
        func='_service_set_light_brightness',
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_LIGHT_COLOR,
        entity_domain=LIGHT_DOMAIN,
        schema={vol.Required(ATTR_LIGHT_COLOR): vol.All(vol.Coerce(list), vol.Length(min=3, max=3))},
        func='_service_set_light_color',
    )
