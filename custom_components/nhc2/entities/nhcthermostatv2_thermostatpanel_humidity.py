from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE

from ..nhccoco.devices.nhcthermostatv2_thermostatpanel import CocoNhcthermostatv2Thermostatpanel
from .nhc_entity import NHCBaseEntity


class Nhc2Nhcthermostatv2ThermostatpanelHumidityEntity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoNhcthermostatv2Thermostatpanel, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_humidity'

        self._attr_device_class = SensorDeviceClass.HUMIDITY
        self._attr_native_value = self._device.humidity
        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_suggested_display_precision = 1
        self._attr_native_precision = 1

    @property
    def name(self) -> str:
        return 'Humidity'

    @property
    def native_value(self) -> float:
        return self._device.humidity
