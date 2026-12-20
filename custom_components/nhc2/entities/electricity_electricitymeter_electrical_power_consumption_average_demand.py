from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfPower

from ..nhccoco.devices.nhc_electricitymeter import CocoNhcElectricitymeter
from .nhc_entity import NHCBaseEntity


class Nhc2ElectricityElectricitymeterElectricalPowerConsumptionAverageDemandEntity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoNhcElectricitymeter, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_electrical_power_consumption_average_demand'

        self._attr_device_class = SensorDeviceClass.POWER
        self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_suggested_display_precision = 0

    @property
    def name(self) -> str:
        return 'Electrical Power Consumption Average Demand'

    @property
    def native_value(self) -> float | None:
        return self._device.value('ElectricalPowerConsumptionAverageDemand')
