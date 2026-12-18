"""Reloading the config entry.

The update listener registered in `async_setup_entry` reloads the entry whenever
its data or user-facing options change. Flows and repairs therefore only update
the entry and leave the reload to that listener: reloading it themselves as well
reloads the entry twice, and Home Assistant reports integrations that do so.
"""
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import CONF_HISTORICAL_STATISTICS_IMPORTED

# Options the integration writes for its own bookkeeping; changing them needs no reload.
INTERNAL_OPTIONS = frozenset({CONF_HISTORICAL_STATISTICS_IMPORTED})


@callback
def reload_relevant(entry: ConfigEntry) -> tuple[dict, dict]:
    """What a reload depends on: the entry's data and its user-facing options."""
    return (
        dict(entry.data),
        {key: value for key, value in entry.options.items() if key not in INTERNAL_OPTIONS},
    )


@callback
def update_data_and_reload(hass: HomeAssistant, entry: ConfigEntry, data: dict) -> None:
    """Update the entry's data and make sure it is reloaded exactly once.

    A changed, loaded entry is reloaded by its update listener. The entry is
    reloaded here instead when the listener won't do it: when the data didn't
    change (the same token entered again, e.g. after the controller was offline),
    or when the entry failed to set up and so never registered the listener.
    """
    was_loaded = entry.state is ConfigEntryState.LOADED
    changed = hass.config_entries.async_update_entry(entry, data=data)
    if not changed or not was_loaded:
        hass.config_entries.async_schedule_reload(entry.entry_id)
