from ..const import PROPERTY_PROGRAM, PROPERTY_AMBIENT_TEMPERATURE, PROPERTY_SETPOINT_TEMPERATURE, \
    PROPERTY_OVERRULE_ACTIVE, PROPERTY_OVERRULE_ACTIVE_VALUE_TRUE, PROPERTY_OVERRULE_ACTIVE_VALUE_FALSE, \
    PROPERTY_OVERRULE_SETPOINT, PROPERTY_OVERRULE_TIME, PROPERTY_DEMAND, PROPERTY_DEMAND_VALUE_COOLING, \
    PROPERTY_DEMAND_VALUE_NONE, PROPERTY_DEMAND_VALUE_HEATING, PROPERTY_HUMIDITY, PROPERTY_HEAT_INDEX, \
    PARAMETER_AMBIENT_TEMPERATURE_REPORTING, PARAMETER_AMBIENT_TEMPERATURE_REPORTING_DISABLED, \
    PARAMETER_HEAT_INDEX_REPORTING, PARAMETER_HEAT_INDEX_REPORTING_DISABLED, PARAMETER_HUMIDITY_REPORTING, \
    PARAMETER_HUMIDITY_REPORTING_DISABLED
from ..helpers import to_float_or_none, to_int_or_none
from .device import CoCoDevice

import logging

_LOGGER = logging.getLogger(__name__)


class CocoNhcthermostatv2Thermostatpanel(CoCoDevice):
    """Niko Home Control thermostat (v2).

    A thermostat with a built-in temperature and humidity sensor. Unlike the touch switch
    thermostat it has no EcoSave, Status or OperationMode property.
    """

    @property
    def program(self) -> str:
        return self.extract_property_value(PROPERTY_PROGRAM)

    @property
    def possible_programs(self) -> list:
        return self.extract_property_definition_description_choices(PROPERTY_PROGRAM)

    @property
    def ambient_temperature(self) -> float:
        return to_float_or_none(self.extract_property_value(PROPERTY_AMBIENT_TEMPERATURE))

    @property
    def supports_ambient_temperature(self) -> bool:
        if self.has_parameter(PARAMETER_AMBIENT_TEMPERATURE_REPORTING) and self.extract_parameter_value(
                PARAMETER_AMBIENT_TEMPERATURE_REPORTING) == PARAMETER_AMBIENT_TEMPERATURE_REPORTING_DISABLED:
            _LOGGER.debug(f'{self.name} does not support ambient temperature, as reporting is disabled.')
            return False
        return self.has_property(PROPERTY_AMBIENT_TEMPERATURE)

    @property
    def humidity(self) -> float:
        return to_float_or_none(self.extract_property_value(PROPERTY_HUMIDITY))

    @property
    def supports_humidity(self) -> bool:
        if self.has_parameter(PARAMETER_HUMIDITY_REPORTING) and self.extract_parameter_value(
                PARAMETER_HUMIDITY_REPORTING) == PARAMETER_HUMIDITY_REPORTING_DISABLED:
            _LOGGER.debug(f'{self.name} does not support humidity, as reporting is disabled.')
            return False
        return self.has_property(PROPERTY_HUMIDITY)

    @property
    def heat_index(self) -> int:
        return to_int_or_none(self.extract_property_value(PROPERTY_HEAT_INDEX))

    @property
    def supports_heat_index(self) -> bool:
        if self.has_parameter(PARAMETER_HEAT_INDEX_REPORTING) and self.extract_parameter_value(
                PARAMETER_HEAT_INDEX_REPORTING) == PARAMETER_HEAT_INDEX_REPORTING_DISABLED:
            _LOGGER.debug(f'{self.name} does not support heat index, as reporting is disabled.')
            return False
        return self.has_property(PROPERTY_HEAT_INDEX)

    @property
    def setpoint_temperature(self) -> float:
        return to_float_or_none(self.extract_property_value(PROPERTY_SETPOINT_TEMPERATURE))

    @property
    def overrule_active(self) -> str:
        return self.extract_property_value(PROPERTY_OVERRULE_ACTIVE)

    @property
    def is_overrule_active(self) -> bool:
        return self.overrule_active == PROPERTY_OVERRULE_ACTIVE_VALUE_TRUE

    @property
    def overrule_setpoint(self) -> float:
        return to_float_or_none(self.extract_property_value(PROPERTY_OVERRULE_SETPOINT))

    @property
    def overrule_setpoint_range(self) -> tuple[float, float, float]:
        return self.extract_property_definition_description_range(PROPERTY_OVERRULE_SETPOINT)

    @property
    def overrule_time(self) -> int:
        return to_int_or_none(self.extract_property_value(PROPERTY_OVERRULE_TIME))

    @property
    def demand(self) -> str:
        return self.extract_property_value(PROPERTY_DEMAND)

    @property
    def is_demand_heating(self) -> bool:
        return self.demand == PROPERTY_DEMAND_VALUE_HEATING

    @property
    def is_demand_cooling(self) -> bool:
        return self.demand == PROPERTY_DEMAND_VALUE_COOLING

    @property
    def is_demand_none(self) -> bool:
        return self.demand == PROPERTY_DEMAND_VALUE_NONE

    def set_program(self, gateway, program: str):
        gateway.add_device_control(
            self.uuid,
            PROPERTY_PROGRAM,
            program
        )

    def set_temperature(self, gateway, temperature: float):
        gateway.add_device_control(self.uuid, PROPERTY_OVERRULE_SETPOINT, str(temperature))
        gateway.add_device_control(self.uuid, PROPERTY_OVERRULE_TIME, '240')
        gateway.add_device_control(self.uuid, PROPERTY_OVERRULE_ACTIVE, PROPERTY_OVERRULE_ACTIVE_VALUE_TRUE)

    def set_overrule_active(self, gateway, active: bool):
        if active:
            # Unlike the touch switch thermostat, the v2 does not go back to the stored overrule
            # setpoint when only OverruleActive is switched on (#336): it keeps the program setpoint.
            # So send the stored overrule setpoint and time along, as set_temperature does.
            if self.overrule_setpoint is not None:
                gateway.add_device_control(self.uuid, PROPERTY_OVERRULE_SETPOINT, str(self.overrule_setpoint))
            gateway.add_device_control(self.uuid, PROPERTY_OVERRULE_TIME, str(self.overrule_time or 240))
            gateway.add_device_control(
                self.uuid,
                PROPERTY_OVERRULE_ACTIVE,
                PROPERTY_OVERRULE_ACTIVE_VALUE_TRUE
            )
        else:
            gateway.add_device_control(
                self.uuid,
                PROPERTY_OVERRULE_ACTIVE,
                PROPERTY_OVERRULE_ACTIVE_VALUE_FALSE
            )
