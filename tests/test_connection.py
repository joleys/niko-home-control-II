"""The setup of a controller waits for the connection, and fails when there is none."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from custom_components.nhc2 import connection
from custom_components.nhc2.nhccoco import coco as coco_module


class FakeGateway:
    """Reports from another thread, like the MQTT client does."""

    address = 'nhc2.local'

    def __init__(self, *events):
        self.events = events
        self.disconnect = MagicMock()

    def set_devices_list_callback(self, on_devices_list):
        self.on_devices_list = on_devices_list

    def connect(self, on_refused):
        self.on_refused = on_refused
        self.report(*self.events)

    def report(self, *events):
        def run():
            for event in events:
                self.on_devices_list() if event == 'devices' else self.on_refused(event)

        thread = threading.Thread(target=run)
        thread.start()
        thread.join()


def connect(gateway, *later_events):
    """Connect, then report later_events. Returns what was passed on after the setup."""
    passed_on = []

    async def run():
        async def add_executor_job(target):
            target()

        hass = SimpleNamespace(loop=asyncio.get_running_loop(), async_add_executor_job=add_executor_job)
        await connection.async_connect(hass, gateway, lambda: passed_on.append('devices'), passed_on.append)
        gateway.report(*later_events)
        await asyncio.sleep(0)

    asyncio.run(run())
    return passed_on


def test_connected_once_the_devices_list_arrives():
    gateway = FakeGateway('devices')

    assert connect(gateway) == []
    gateway.disconnect.assert_not_called()


def test_later_events_are_passed_on():
    assert connect(FakeGateway('devices'), 'devices', 3, 4) == ['devices', 3, 4]


@pytest.mark.parametrize(('code', 'error'), [
    (1, ConfigEntryNotReady), (3, ConfigEntryNotReady), (4, ConfigEntryAuthFailed), (5, ConfigEntryAuthFailed),
])
def test_a_refused_connection_fails_the_setup(code, error):
    # The client keeps trying until it is disconnected; only the first answer counts
    gateway = FakeGateway(code, code)

    with pytest.raises(error):
        connect(gateway)

    gateway.disconnect.assert_called_once()


def test_no_answer_makes_home_assistant_try_again_later():
    gateway = FakeGateway()

    with patch.object(connection, 'CONNECT_TIMEOUT', 0.01), pytest.raises(ConfigEntryNotReady, match='nhc2.local'):
        connect(gateway)

    gateway.disconnect.assert_called_once()


def test_a_devices_list_without_supported_devices_completes_the_setup():
    client = MagicMock()
    with patch.object(coco_module.NHCMQTTClient, 'create', return_value=client):
        coco = coco_module.CoCo('nhc2.local', 'hobby', 'token')
    on_devices_list = MagicMock()
    coco.set_devices_list_callback(on_devices_list)
    coco.connect()

    message = SimpleNamespace(
        topic='hobby/control/devices/rsp', payload='{"Method": "devices.list", "Params": [{"Devices": []}]}'
    )
    client.on_message(client, None, message)
    client.on_message(client, None, message)
    coco.disconnect()

    on_devices_list.assert_called_once()
