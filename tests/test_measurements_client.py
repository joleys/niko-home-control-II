"""An unreachable measurements API is logged once, not for every measurement and every hour."""
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.nhc2.nhccoco import measurements_client
from custom_components.nhc2.nhccoco.measurements_client import MeasurementsClient
from tests.test_statistics_coordinator import make_coordinator


def answer(status=200, body=b'{"Values": []}'):
    response = MagicMock(status=status, read=AsyncMock(return_value=body), text=AsyncMock(return_value='busy'))
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=response)
    context.__aexit__ = AsyncMock(return_value=False)
    return context


@pytest.fixture
def client(caplog):
    caplog.set_level('INFO', logger=measurements_client.__name__)
    client = MeasurementsClient('nhc2.local', 'token', ssl_context=MagicMock())
    client._session = MagicMock(closed=False)
    return client


def fetch(client, prop='ElectricalEnergy'):
    now = datetime(2026, 12, 30)
    return asyncio.run(client.get_aggregated_measurements('uuid', prop, 'hour', now, now))


def test_an_outage_is_logged_once_and_so_is_its_end(client, caplog):
    client._session.get.side_effect = aiohttp.ClientConnectionError('refused')
    assert fetch(client) is None
    assert fetch(client, 'GasVolume') is None
    assert not client.available
    assert caplog.messages == ['The measurements of nhc2.local are unavailable: refused']

    client._session.get.side_effect = None
    client._session.get.return_value = answer()
    fetch(client)
    fetch(client)
    assert client.available
    assert caplog.messages[1:] == ['The measurements of nhc2.local are available again']


def test_a_timeout_still_stops_the_import(client, caplog):
    client._session.get.side_effect = TimeoutError()
    for _ in range(2):
        with pytest.raises(TimeoutError):
            fetch(client)
    assert caplog.messages == ['The measurements of nhc2.local are unavailable: TimeoutError']


def test_a_refused_measurement_is_logged_once_until_it_works(client, caplog):
    client._session.get.return_value = answer(status=503)
    fetch(client)
    fetch(client)
    assert len(caplog.messages) == 1

    client._session.get.return_value = answer()
    fetch(client)
    client._session.get.return_value = answer(status=503)
    fetch(client)
    assert len(caplog.messages) == 2


def test_the_coordinator_does_not_report_missing_data_during_an_outage(monkeypatch, caplog):
    from custom_components.nhc2 import coordinator as module

    monkeypatch.setattr(module, 'get_instance', lambda hass: MagicMock(async_add_executor_job=AsyncMock(return_value={})))
    client = MagicMock(available=False, get_aggregated_measurements=AsyncMock(return_value=None))
    coordinator = make_coordinator(client)

    asyncio.run(coordinator._import_property_data(MagicMock(uuid='uuid'), 'ElectricalEnergy'))

    assert not [record for record in caplog.records if record.levelname == 'WARNING']
    assert not coordinator._reported_empty
