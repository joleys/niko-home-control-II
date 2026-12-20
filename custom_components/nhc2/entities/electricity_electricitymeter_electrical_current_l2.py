from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfElectricCurrent

from ..nhccoco.devices.nhc_electricitymeter import CocoNhcElectricitymeter
from .nhc_entity import NHCBaseEntity


class Nhc2ElectricityElectricitymeterElectricalCurrentL2Entity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoNhcElectricitymeter, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_electrical_current_l2'

        self._attr_device_class = SensorDeviceClass.CURRENT
        self._attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_suggested_display_precision = 0

    @property
    def name(self) -> str:
        return 'Electrical Current L2'

    @property
    def native_value(self) -> float | None:
        return self._device.value('ElectricalCurrentL2')
