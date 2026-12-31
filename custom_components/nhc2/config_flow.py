"""Config flow to configure component."""
import asyncio
from collections.abc import Mapping
from typing import Any
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_USERNAME, CONF_PASSWORD, CONF_PORT
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .nhccoco.coco_login_validation import CoCoLoginValidation
from .hobbytoken import HobbyToken
from .entry_reload import update_data_and_reload
from .const import (
    DOMAIN,
    DEFAULT_USERNAME,
    DEFAULT_PORT,
    DEFAULT_VIDEO_DOOR_STATION_PASSWORD,
    CONF_ENABLE_STATISTICS,
    CONF_ENABLE_STREAMING,
    CONF_IMPORT_HISTORICAL_STATISTICS,
    CONF_HISTORICAL_STATISTICS_IMPORTED,
    CONF_PREFIX_LOCATION_IN_DEVICE_NAME,
    CONF_VIDEO_DOOR_STATION_PASSWORD,
)

REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): vol.In([DEFAULT_USERNAME]), # username isn't actually editable
        vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    }
)


async def _is_reachable(host: str, port: int, timeout: float = 10) -> bool:
    """Whether something accepts connections on this host and port."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (OSError, UnicodeError, asyncio.TimeoutError):
        return False
    writer.close()
    return True


async def _check_token(host: str, token: str) -> dict[str, str]:
    """Check that the controller accepts this token. Returns the errors to show in the form."""
    if not HobbyToken(token).is_a_token():
        return {"base": "password_not_a_token"}

    check = await CoCoLoginValidation(host, DEFAULT_USERNAME, token, DEFAULT_PORT).check_connection()
    if check > 0:
        return {"base": f"login_check_fail_{check}"}

    return {}


@config_entries.HANDLERS.register(DOMAIN)
class Nhc2FlowHandler(config_entries.ConfigFlow):
    """Config flow for NHC2 platform."""

    VERSION = 2

    def __init__(self):
        """Init NHC2FlowHandler."""
        self._errors = {}
        self._host = None
        self._password = None

    @staticmethod
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return Nhc2OptionsFlowHandler(config_entry)

    async def async_step_import(self, user_input):
        """Import a config entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        return self.async_create_entry(
            title="configuration.yaml", data=user_input
        )

    async def async_step_user(self, user_input=None):
        """Handle a flow initialized by the user."""
        if user_input is None:
            return await self._show_host_config_form()

        self._errors = {}

        # Determine host from stored state (normal path) or fall back to user_input when provided
        host = self._host or user_input.get(CONF_HOST)
        if host is None:
            self._errors["base"] = "no_controller_found"
            return await self._show_host_config_form()

        # Make sure the controller is not already configured
        matches = list(
            filter(
                lambda x: x.data.get(CONF_HOST) == host,
                self.hass.config_entries.async_entries(DOMAIN),
            )
        )
        if len(matches) > 0:
            return self.async_abort(reason="single_instance_allowed")

        self._host = host
        password = user_input[CONF_PASSWORD]

        self._errors = await _check_token(host, password)
        if self._errors:
            return await self._show_user_config_form()

        # Store password for statistics options step
        self._password = password
        return await self.async_step_statistics_options()

    async def async_step_statistics_options(self, user_input=None):
        """Handle statistics configuration."""
        if user_input is not None:
            # Create entry with all configuration
            return self.async_create_entry(
                title=DEFAULT_USERNAME + ' (' + self._host + ')',
                data={
                    CONF_HOST: self._host,
                    CONF_PORT: DEFAULT_PORT,
                    CONF_USERNAME: DEFAULT_USERNAME,
                    CONF_PASSWORD: self._password
                },
                options={
                    CONF_ENABLE_STATISTICS: user_input.get(CONF_ENABLE_STATISTICS, False),
                    CONF_IMPORT_HISTORICAL_STATISTICS: user_input.get(CONF_IMPORT_HISTORICAL_STATISTICS, False),
                    CONF_HISTORICAL_STATISTICS_IMPORTED: False,
                }
            )

        return self.async_show_form(
            step_id="statistics_options",
            data_schema=vol.Schema({
                vol.Optional(CONF_ENABLE_STATISTICS, default=False): bool,
                vol.Optional(CONF_IMPORT_HISTORICAL_STATISTICS, default=False): bool,
            }),
            description_placeholders={
                "host": self._host
            }
        )

    async def _show_host_config_form(self):
        """Show the form to manually enter an IP / hostname."""
        return self.async_show_form(
            step_id='host',
            errors=self._errors,
            data_schema=vol.Schema({
                vol.Required(CONF_HOST): str
            })
        )

    async def async_step_host(self, user_input=None):
        self._errors = {}
        if user_input is None:
            return await self._show_host_config_form()

        host = user_input[CONF_HOST].strip()
        if not await _is_reachable(host, DEFAULT_PORT):
            self._errors["base"] = "no_controller_found"
            return await self._show_host_config_form()

        self._host = host
        return await self._show_user_config_form()

    async def _show_user_config_form(self):
        """Show form to enter the credentials."""
        return self.async_show_form(
            step_id='user',
            errors=self._errors,
            description_placeholders={
                "host": self._host
            },
            data_schema=REAUTH_SCHEMA
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        """The controller refused the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        """Ask for a new token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await _check_token(entry.data[CONF_HOST], user_input[CONF_PASSWORD])
            if not errors:
                self._store_token(entry, user_input[CONF_PASSWORD])
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            description_placeholders={"host": entry.data[CONF_HOST]},
            data_schema=REAUTH_SCHEMA
        )

    def _store_token(self, entry: config_entries.ConfigEntry, token: str) -> None:
        update_data_and_reload(self.hass, entry, {
            **entry.data,
            # Entries that still use a touch profile switch to the Hobby API here
            CONF_USERNAME: DEFAULT_USERNAME,
            CONF_PORT: DEFAULT_PORT,
            CONF_PASSWORD: token,
        })

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None):
        """Enter a new token for a controller that is already set up."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await _check_token(entry.data[CONF_HOST], user_input[CONF_PASSWORD])
            if not errors:
                self._store_token(entry, user_input[CONF_PASSWORD])
                return self.async_abort(reason="reconfigure_successful")

        placeholders = {"host": entry.data[CONF_HOST]}
        if entry.data[CONF_USERNAME] != DEFAULT_USERNAME:
            return self.async_show_form(
                step_id="reconfigure_use_token",
                errors=errors,
                description_placeholders=placeholders,
                data_schema=REAUTH_SCHEMA
            )

        expiration = HobbyToken(entry.data[CONF_PASSWORD]).get_expiration_date()
        return self.async_show_form(
            step_id="reconfigure",
            errors=errors,
            description_placeholders={**placeholders, "expiration": expiration.strftime("%d/%m/%y")},
            data_schema=REAUTH_SCHEMA
        )

    async def async_step_reconfigure_use_token(self, user_input: dict[str, Any] | None = None):
        """Same form as reconfigure, with an explanation for entries that use a touch profile."""
        return await self.async_step_reconfigure(user_input)


class Nhc2OptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for NHC2."""

    def __init__(self, config_entry: config_entries.ConfigEntry):
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        if user_input is not None:
            # Preserve existing historical import settings
            # (historical import is only configurable during initial setup)
            preserved_options = {
                CONF_IMPORT_HISTORICAL_STATISTICS: self._config_entry.options.get(CONF_IMPORT_HISTORICAL_STATISTICS, False),
                CONF_HISTORICAL_STATISTICS_IMPORTED: self._config_entry.options.get(CONF_HISTORICAL_STATISTICS_IMPORTED, False),
            }
            options = {**preserved_options, **user_input}
            # Keep the saved password out of the form. A blank field leaves it unchanged.
            password = options.pop(CONF_VIDEO_DOOR_STATION_PASSWORD, None) or self._config_entry.options.get(
                CONF_VIDEO_DOOR_STATION_PASSWORD
            )
            if password and password != DEFAULT_VIDEO_DOOR_STATION_PASSWORD:
                options[CONF_VIDEO_DOOR_STATION_PASSWORD] = password
            return self.async_create_entry(title="", data=options)

        # Get current options
        current_enable = self._config_entry.options.get(CONF_ENABLE_STATISTICS, False)
        current_prefix = self._config_entry.options.get(CONF_PREFIX_LOCATION_IN_DEVICE_NAME, False)
        current_streaming = self._config_entry.options.get(CONF_ENABLE_STREAMING, False)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional(CONF_ENABLE_STATISTICS, default=current_enable): bool,
                vol.Optional(CONF_PREFIX_LOCATION_IN_DEVICE_NAME, default=current_prefix): bool,
                # Opt-in, off by default
                vol.Optional(CONF_ENABLE_STREAMING, default=current_streaming): bool,
                vol.Optional(CONF_VIDEO_DOOR_STATION_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            })
        )
