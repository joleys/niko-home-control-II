from homeassistant.components.sensor import SensorEntity, SensorDeviceClass

from ..nhccoco.devices.generic_energymanager import CocoGenericEnergymanager
from ..entity import NHCBaseEntity


class Nhc2GenericEnergymanagerStatusEntity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoGenericEnergymanager, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_status'

        self._attr_device_class = SensorDeviceClass.ENUM
        self._attr_options = self._device.possible_status

    @property
    def name(self) -> str:
        return 'Status'

    @property
    def native_value(self) -> str | None:
        return self._device.status
