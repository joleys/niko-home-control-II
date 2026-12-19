from homeassistant.components.climate import ClimateEntity, HVACMode, HVACAction, ClimateEntityFeature, \
    ATTR_TEMPERATURE, PRESET_COMFORT, PRESET_ECO, PRESET_SLEEP
from homeassistant.const import UnitOfTemperature

from ..nhccoco.const import PROPERTY_PROGRAM_VALUE_DAY, PROPERTY_PROGRAM_VALUE_ECO, PROPERTY_PROGRAM_VALUE_NIGHT, \
    PROPERTY_PROGRAM_VALUE_OFF, PROPERTY_PROGRAM_VALUE_PROG_1

from ..nhccoco.devices.nhcthermostatv2_thermostatpanel import CocoNhcthermostatv2Thermostatpanel
from .nhc_entity import NHCBaseEntity


class Nhc2Nhcthermostatv2ThermostatpanelClimateEntity(NHCBaseEntity, ClimateEntity):
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, device_instance: CocoNhcthermostatv2Thermostatpanel, hub, gateway):
        """Initialize a climate entity."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid

        min_value, max_value, step = self._device.overrule_setpoint_range

        self._attr_native_temperature_unit = UnitOfTemperature.CELSIUS
        self._attr_precision = step
        self._attr_native_target_temperature_high = max_value
        self._attr_native_target_temperature_low = min_value
        self._attr_target_temperature_step = step
        self._attr_max_temp = max_value
        self._attr_min_temp = min_value
        self._enable_turn_on_off_backwards_compatibility = False
        self._attr_supported_features = (ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE
                                         | ClimateEntityFeature.TURN_OFF)
        self._attr_hvac_modes = [
            HVACMode.AUTO,
            HVACMode.HEAT_COOL,
            HVACMode.OFF,
        ]
        # The thermostat measures humidity itself; show it in the thermostat dialog when reported.
        self._supports_humidity = self._device.supports_humidity

    @property
    def native_current_temperature(self) -> float:
        return self._device.ambient_temperature

    @property
    def native_target_temperature(self) -> float:
        return self._device.setpoint_temperature

    @property
    def current_humidity(self) -> float | None:
        return self._device.humidity if self._supports_humidity else None

    @property
    def hvac_mode(self):
        # The mode follows the program: Off is off, every other program runs automatically.
        # Whether the room is heating or cooling right now is hvac_action (from Demand).
        if self._device.program is None:
            return None
        if self._device.program == PROPERTY_PROGRAM_VALUE_OFF:
            return HVACMode.OFF
        return HVACMode.AUTO

    @property
    def hvac_action(self):
        if self._device.program == PROPERTY_PROGRAM_VALUE_OFF:
            return HVACAction.OFF
        if self._device.is_demand_heating:
            return HVACAction.HEATING
        if self._device.is_demand_cooling:
            return HVACAction.COOLING

        return HVACAction.IDLE

    @property
    def preset_mode(self) -> str:
        if self._device.program == PROPERTY_PROGRAM_VALUE_ECO:
            return PRESET_ECO
        if self._device.program == PROPERTY_PROGRAM_VALUE_DAY:
            return PRESET_COMFORT
        if self._device.program == PROPERTY_PROGRAM_VALUE_NIGHT:
            return PRESET_SLEEP

        return self._device.program

    @property
    def preset_modes(self) -> list[str]:
        modes = []
        for program in self._device.possible_programs:
            if program == PROPERTY_PROGRAM_VALUE_ECO:
                modes.append(PRESET_ECO)
            elif program == PROPERTY_PROGRAM_VALUE_DAY:
                modes.append(PRESET_COMFORT)
            elif program == PROPERTY_PROGRAM_VALUE_NIGHT:
                modes.append(PRESET_SLEEP)
            else:
                modes.append(program)

        return modes

    async def async_set_hvac_mode(self, hvac_mode: str):
        if hvac_mode == HVACMode.AUTO or hvac_mode == HVACMode.HEAT_COOL:
            self._device.set_program(self._gateway, PROPERTY_PROGRAM_VALUE_PROG_1)
        if hvac_mode == HVACMode.OFF:
            self._device.set_program(self._gateway, PROPERTY_PROGRAM_VALUE_OFF)
        self.schedule_update_ha_state()

    async def async_set_preset_mode(self, preset_mode: str):
        if preset_mode == PRESET_ECO:
            program = PROPERTY_PROGRAM_VALUE_ECO
        elif preset_mode == PRESET_COMFORT:
            program = PROPERTY_PROGRAM_VALUE_DAY
        elif preset_mode == PRESET_SLEEP:
            program = PROPERTY_PROGRAM_VALUE_NIGHT
        else:
            program = preset_mode

        self._device.set_program(self._gateway, program)
        self.schedule_update_ha_state()

    async def async_set_temperature(self, **kwargs):
        temperature = float(kwargs.get(ATTR_TEMPERATURE))
        self._device.set_temperature(self._gateway, temperature)
        self.schedule_update_ha_state()

    async def async_turn_off(self):
        self._device.set_program(self._gateway, PROPERTY_PROGRAM_VALUE_OFF)
        self.schedule_update_ha_state()
