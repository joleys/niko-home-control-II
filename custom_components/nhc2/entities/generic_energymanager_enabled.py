from homeassistant.components.switch import SwitchEntity, SwitchDeviceClass

from ..nhccoco.devices.generic_energymanager import CocoGenericEnergymanager
from ..entity import NHCBaseEntity


class Nhc2GenericEnergymanagerEnabledEntity(NHCBaseEntity, SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoGenericEnergymanager, hub, gateway):
        """Initialize a switch."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_enabled'

        self._attr_device_class = SwitchDeviceClass.SWITCH

    @property
    def name(self) -> str:
        return 'Enabled'

    @property
    def is_on(self) -> bool:
        return self._device.is_enabled

    async def async_turn_on(self, **kwargs):
        self._device.set_enabled(self._gateway, True)
        self.schedule_update_ha_state()

    async def async_turn_off(self, **kwargs):
        self._device.set_enabled(self._gateway, False)
        self.schedule_update_ha_state()
