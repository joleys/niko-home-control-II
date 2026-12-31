from homeassistant.components.sensor import SensorEntity

from ..nhccoco.devices.generic_energymanager import CocoGenericEnergymanager
from ..entity import NHCBaseEntity


class Nhc2GenericEnergymanagerStatusReasonEntity(NHCBaseEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoGenericEnergymanager, hub, gateway):
        """Initialize a sensor."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_status_reason'

    @property
    def name(self) -> str:
        return 'Status Reason'

    @property
    def native_value(self) -> str | None:
        return self._device.status_reason
