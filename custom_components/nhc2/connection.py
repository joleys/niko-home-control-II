"""Connecting to the controller while Home Assistant sets up the config entry.

The gateway connects in a thread of its own and reports back through callbacks. This turns
the first answer into the outcome of the setup, and passes later events on.
"""
import asyncio
from collections.abc import Callable

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .nhccoco.coco import CoCo
from .nhccoco.const import MQTT_RC_CODES

# From connecting up to and including the first devices list
CONNECT_TIMEOUT = 20

# 4: bad username or password, 5: not authorised
AUTH_FAILURES = (4, 5)


async def async_connect(
        hass: HomeAssistant,
        gateway: CoCo,
        on_devices_list: Callable[[], None],
        on_refused: Callable[[int], None],
) -> None:
    """Connect and wait for the devices list.

    Raises ConfigEntryAuthFailed when the controller refuses the token, and
    ConfigEntryNotReady when it cannot be reached. The gateway is disconnected then.

    After that, on_devices_list and on_refused are called in the event loop for every new
    devices list and every refused reconnect.
    """
    connected: asyncio.Future[None] = hass.loop.create_future()

    def is_set_up() -> bool:
        """False once the setup failed: the gateway may still report until it is disconnected."""
        return connected.done() and not connected.cancelled() and connected.exception() is None

    @callback
    def handle_devices_list() -> None:
        if not connected.done():
            connected.set_result(None)
        elif is_set_up():
            on_devices_list()

    @callback
    def handle_refused(code: int) -> None:
        if not connected.done():
            error = ConfigEntryAuthFailed if code in AUTH_FAILURES else ConfigEntryNotReady
            connected.set_exception(error(MQTT_RC_CODES[code]))
        elif is_set_up():
            on_refused(code)

    # The gateway calls these from its own thread
    gateway.set_devices_list_callback(lambda: hass.loop.call_soon_threadsafe(handle_devices_list))

    succeeded = False
    try:
        gateway.connect(lambda code: hass.loop.call_soon_threadsafe(handle_refused, code))
        async with asyncio.timeout(CONNECT_TIMEOUT):
            await connected
        succeeded = True
    except TimeoutError as err:
        raise ConfigEntryNotReady(f"No answer from the controller at {gateway.address}") from err
    finally:
        if not succeeded:
            # Home Assistant tries again with a new gateway
            await hass.async_add_executor_job(gateway.disconnect)
