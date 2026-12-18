"""The entry is reloaded exactly once, by its update listener (issue #332).

The reconfigure flow and the repair flows used to update the entry and reload it
themselves, while the update listener reloaded it as well. Writing the
historical-import flag into the options reloaded the whole integration too.
"""
import ast
import asyncio
import pathlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.nhc2 import async_options_updated
from custom_components.nhc2.const import (
    CONF_ENABLE_STATISTICS,
    CONF_HISTORICAL_STATISTICS_IMPORTED,
    KEY_RELOAD_SNAPSHOT,
)
from custom_components.nhc2.entry_reload import reload_relevant, update_data_and_reload

COMPONENT = pathlib.Path(__file__).parent.parent / 'custom_components' / 'nhc2'

DATA = {'host': 'nhc2.local', 'username': 'hobby', 'password': 'old-token', 'port': 8884}
OPTIONS = {CONF_ENABLE_STATISTICS: True, CONF_HISTORICAL_STATISTICS_IMPORTED: False}


def make_entry(data=None, options=None, state=ConfigEntryState.LOADED):
    return SimpleNamespace(
        entry_id='abc123',
        data=dict(DATA if data is None else data),
        options=dict(OPTIONS if options is None else options),
        state=state,
    )


def make_hass(snapshot_of=None, update_changes=True):
    hass = MagicMock()
    hass.data = {}
    if snapshot_of is not None:
        hass.data[KEY_RELOAD_SNAPSHOT] = {snapshot_of.entry_id: reload_relevant(snapshot_of)}
    hass.config_entries.async_reload = AsyncMock()
    hass.config_entries.async_update_entry = MagicMock(return_value=update_changes)
    hass.config_entries.async_schedule_reload = MagicMock()
    return hass


# --- the update listener -------------------------------------------------------

def test_listener_ignores_the_internal_import_flag():
    hass = make_hass(snapshot_of=make_entry())
    entry = make_entry(options={**OPTIONS, CONF_HISTORICAL_STATISTICS_IMPORTED: True})

    asyncio.run(async_options_updated(hass, entry))

    hass.config_entries.async_reload.assert_not_awaited()


def test_listener_reloads_when_a_user_option_changes():
    hass = make_hass(snapshot_of=make_entry())
    entry = make_entry(options={**OPTIONS, CONF_ENABLE_STATISTICS: False})

    asyncio.run(async_options_updated(hass, entry))

    hass.config_entries.async_reload.assert_awaited_once_with('abc123')


def test_listener_reloads_when_the_data_changes():
    hass = make_hass(snapshot_of=make_entry())
    entry = make_entry(data={**DATA, 'password': 'new-token'})

    asyncio.run(async_options_updated(hass, entry))

    hass.config_entries.async_reload.assert_awaited_once_with('abc123')


def test_listener_reloads_without_a_snapshot():
    hass = make_hass()

    asyncio.run(async_options_updated(hass, make_entry()))

    hass.config_entries.async_reload.assert_awaited_once_with('abc123')


# --- flows and repairs only update ---------------------------------------------

def test_changed_loaded_entry_is_left_to_the_listener():
    hass = make_hass(update_changes=True)

    update_data_and_reload(hass, make_entry(), {**DATA, 'password': 'new-token'})

    hass.config_entries.async_schedule_reload.assert_not_called()
    hass.config_entries.async_reload.assert_not_awaited()


def test_unchanged_data_is_still_reloaded_once():
    """Entering the same token again (e.g. after the controller was offline) retries."""
    hass = make_hass(update_changes=False)

    update_data_and_reload(hass, make_entry(), dict(DATA))

    hass.config_entries.async_schedule_reload.assert_called_once_with('abc123')


@pytest.mark.parametrize('state', [ConfigEntryState.SETUP_ERROR, ConfigEntryState.SETUP_RETRY,
                                   ConfigEntryState.NOT_LOADED])
def test_entry_without_listener_is_reloaded_once(state):
    """An entry that failed to set up never registered its update listener."""
    hass = make_hass(update_changes=True)

    update_data_and_reload(hass, make_entry(state=state), {**DATA, 'password': 'new-token'})

    hass.config_entries.async_schedule_reload.assert_called_once_with('abc123')


@pytest.mark.parametrize('module', ['config_flow.py', 'repairs.py'])
def test_flows_do_not_reload_the_entry_themselves(module):
    tree = ast.parse((COMPONENT / module).read_text())
    called = {node.func.attr for node in ast.walk(tree)
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}

    assert 'async_update_reload_and_abort' not in called
    assert 'async_reload' not in called
