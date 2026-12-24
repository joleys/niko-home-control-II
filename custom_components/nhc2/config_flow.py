"""Config flow to configure component."""
import asyncio
from typing import Any, Mapping
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.const import CONF_HOST, CONF_USERNAME, CONF_PASSWORD, CONF_PORT
from .nhccoco.coco_login_validation import CoCoLoginValidation
from.hobbytoken import HobbyToken
from .entry_reload import update_data_and_reload
from .const import (
    DOMAIN,
    DEFAULT_USERNAME,
    DEFAULT_PORT,
    CONF_ENABLE_STATISTICS,
    CONF_ENABLE_STREAMING,
    CONF_IMPORT_HISTORICAL_STATISTICS,
    CONF_HISTORICAL_STATISTICS_IMPORTED,
    CONF_PREFIX_LOCATION_IN_DEVICE_NAME,
)

import logging

_LOGGER = logging.getLogger(__name__)


REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): vol.In([DEFAULT_USERNAME]), # username isn't actually editable
        vol.Required(CONF_PASSWORD): str,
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

        if not HobbyToken(password).is_a_token():
            self._errors["base"] = ("password_not_a_token")
            return await self._show_user_config_form()
    
        validator = CoCoLoginValidation(host, DEFAULT_USERNAME, password, DEFAULT_PORT)
        check = await validator.check_connection()
        if check > 0:
            self._errors["base"] = ("login_check_fail_%d" % check)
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
                vol.Required(CONF_HOST, default=None): str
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

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None):
        errors = {}
        config_entry = self._get_reconfigure_entry()
        self._host = config_entry.data[CONF_HOST]

        if user_input is not None:
            if not HobbyToken(user_input[CONF_PASSWORD]).is_a_token():
                errors[CONF_PASSWORD] = ("password_not_a_token")
            else:
                validator = CoCoLoginValidation(config_entry.data[CONF_HOST], DEFAULT_USERNAME, user_input[CONF_PASSWORD], DEFAULT_PORT)
                check = await validator.check_connection()
                if check > 0:
                    errors["base"] = ("login_check_fail_%d" % check)
                else:
                    entry = self._get_reconfigure_entry()
                    update_data_and_reload(
                        self.hass, entry, {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
                    )
                    return self.async_abort(reason="reconfigure_successful")

        if config_entry.data[CONF_USERNAME] == DEFAULT_USERNAME:
            return self.async_show_form(
                step_id="reconfigure",
                errors=errors,
                description_placeholders={
                    "host": config_entry.data[CONF_HOST],
                    "expiration": HobbyToken(config_entry.data[CONF_PASSWORD]).get_expiration_date().strftime("%d/%m/%y")
                },
                data_schema=REAUTH_SCHEMA
            )
        else:
            return self.async_show_form(
                step_id="reconfigure_use_token",
                errors=errors,
                description_placeholders={
                    "host": config_entry.data[CONF_HOST]
                },
                data_schema=REAUTH_SCHEMA
            )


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
            # Merge user input with preserved options
            return self.async_create_entry(title="", data={**preserved_options, **user_input})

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
            })
        )
