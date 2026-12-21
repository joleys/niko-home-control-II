from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfEnergy

from ..nhccoco.devices.nhc_electricitymeter import CocoNhcElectricitymeter
from .nhc_entity import NHCBaseEntity


class Nhc2ElectricityElectricitymeterElectricalEnergyConsumptionTariff2Entity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoNhcElectricitymeter, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_electrical_energy_consumption_tariff2'

        self._attr_device_class = SensorDeviceClass.ENERGY
        # The meter reports Wh (Motiv device model docs); shown in kWh.
        self._attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR
        self._attr_suggested_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_suggested_display_precision = 3

    @property
    def name(self) -> str:
        return 'Electrical Energy Consumption Tariff 2'

    @property
    def native_value(self) -> float | None:
        return self._device.value('ElectricalEnergyConsumptionTariff2')
