"""`import_statistics` works for every controller, not only for the last one set up."""
import asyncio
import pathlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import voluptuous as vol
import yaml
from homeassistant.exceptions import ServiceValidationError

from custom_components.nhc2 import async_setup
from custom_components.nhc2.services import IMPORT_STATISTICS_SCHEMA, async_import_statistics

COMPONENT = pathlib.Path(__file__).parent.parent / 'custom_components' / 'nhc2'


def make_hass(*entry_ids):
    hass = MagicMock()
    hass.config_entries.async_loaded_entries.return_value = [
        SimpleNamespace(entry_id=entry_id, title=entry_id, runtime_data=SimpleNamespace(
            statistics_coordinator=MagicMock(async_import_longterm_data=AsyncMock(), async_import_recent_data=AsyncMock())
        )) for entry_id in entry_ids
    ]
    return hass


def call_service(hass, **data):
    asyncio.run(async_import_statistics(SimpleNamespace(hass=hass, data=IMPORT_STATISTICS_SCHEMA(data))))


def imports(hass, entry_id):
    entries = hass.config_entries.async_loaded_entries()
    coordinator = next(entry for entry in entries if entry.entry_id == entry_id).runtime_data.statistics_coordinator
    return coordinator.async_import_longterm_data.await_count, coordinator.async_import_recent_data.await_count


def test_registered_without_a_configured_controller():
    hass = make_hass()

    assert asyncio.run(async_setup(hass, {}))

    registered = {call.args[:2] for call in hass.services.async_register.call_args_list}
    assert registered == {
        ('nhc2', 'import_statistics'), ('nhc2', 'set_light_brightness'), ('nhc2', 'set_light_color'),
    }


def test_every_action_is_described():
    described = yaml.safe_load((COMPONENT / 'services.yaml').read_text())
    assert described.keys() == {'import_statistics', 'set_light_brightness', 'set_light_color'}


def test_imports_recent_data_for_all_controllers_by_default():
    hass = make_hass('home', 'office')
    call_service(hass)
    assert imports(hass, 'home') == imports(hass, 'office') == (0, 1)


@pytest.mark.parametrize(('import_type', 'expected'), [('recent', (0, 1)), ('longterm', (1, 0)), ('both', (1, 1))])
def test_a_single_controller_can_be_chosen(import_type, expected):
    hass = make_hass('home', 'office')
    call_service(hass, import_type=import_type, config_entry_id='home')
    assert imports(hass, 'home') == expected
    assert imports(hass, 'office') == (0, 0)


@pytest.mark.parametrize('data', [{}, {'config_entry_id': 'unknown'}])
def test_no_matching_controller_is_an_error(data):
    with pytest.raises(ServiceValidationError):
        call_service(make_hass(*(['home'] if data else [])), **data)


def test_an_unknown_import_type_is_refused():
    with pytest.raises(vol.Invalid):
        IMPORT_STATISTICS_SCHEMA({'import_type': 'everything'})
