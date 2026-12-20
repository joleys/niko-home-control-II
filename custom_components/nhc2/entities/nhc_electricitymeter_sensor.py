import re

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfPower, UnitOfElectricCurrent, UnitOfEnergy

from ..nhccoco.devices.nhc_electricitymeter import CocoNhcElectricitymeter
from .nhc_entity import NHCBaseEntity

_POWER = (SensorDeviceClass.POWER, UnitOfPower.WATT, SensorStateClass.MEASUREMENT, 0)
_CURRENT = (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE, SensorStateClass.MEASUREMENT, 0)
# ASSUMPTION (to confirm with a real value): the tariff counters are in kWh.
_ENERGY = (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL_INCREASING, 3)

# property -> (name, (device class, unit, state class, display precision))
METER_SENSORS = {
    'ElectricalPowerConsumption': ('Electrical Power Consumption', _POWER),
    'ElectricalPowerProduction': ('Electrical Power Production', _POWER),
    'ElectricalPowerConsumptionL1': ('Electrical Power Consumption L1', _POWER),
    'ElectricalPowerConsumptionL2': ('Electrical Power Consumption L2', _POWER),
    'ElectricalPowerConsumptionL3': ('Electrical Power Consumption L3', _POWER),
    'ElectricalCurrentL1': ('Electrical Current L1', _CURRENT),
    'ElectricalCurrentL2': ('Electrical Current L2', _CURRENT),
    'ElectricalCurrentL3': ('Electrical Current L3', _CURRENT),
    'ElectricalPowerConsumptionAverageDemand': ('Electrical Power Consumption Average Demand', _POWER),
    'ElectricalPowerConsumptionMonthlyPeak': ('Electrical Power Consumption Monthly Peak', _POWER),
    'ElectricalEnergyConsumptionTariff1': ('Electrical Energy Consumption Tariff 1', _ENERGY),
    'ElectricalEnergyConsumptionTariff2': ('Electrical Energy Consumption Tariff 2', _ENERGY),
    'ElectricalEnergyProductionTariff1': ('Electrical Energy Production Tariff 1', _ENERGY),
    'ElectricalEnergyProductionTariff2': ('Electrical Energy Production Tariff 2', _ENERGY),
}


def _snake(name: str) -> str:
    return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()


class Nhc2NhcElectricitymeterSensorEntity(NHCBaseEntity, SensorEntity):
    """One value of the digital electricity meter, as streamed by the controller (FOR EVALUATION)."""
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoNhcElectricitymeter, hub, gateway, property_key: str):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)
        self._property_key = property_key
        name, (device_class, unit, state_class, precision) = METER_SENSORS[property_key]

        self._attr_unique_id = device_instance.uuid + '_' + _snake(property_key)
        self._attr_name = name
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state_class
        self._attr_suggested_display_precision = precision

    @property
    def native_value(self) -> float | None:
        return self._device.value(self._property_key)
