from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.entity import EntityCategory

from ..nhccoco.devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter
from .nhc_entity import NHCBaseEntity


class Nhc2ElectricityClampCentralmeterStartStreamEntity(NHCBaseEntity, ButtonEntity):
    """FOR EVALUATION: asks the controller to stream this clamp's live values for an hour.

    For controllers that run no stream of their own for the clamp, so the per-phase
    power sensors (Electrical Power 1-3) stay unknown.
    """
    _attr_has_entity_name = True

    def __init__(self, device_instance: CocoElectricityClampCentralmeter, hub, gateway):
        """Initialize a button."""
        super().__init__(device_instance, hub, gateway)

        self._attr_unique_id = device_instance.uuid + '_start_stream'
        self._attr_entity_category = EntityCategory.CONFIG
        self._attr_icon = 'mdi:play-network'
        self._attr_available = True  # Pressing it does not depend on the device being online

    @property
    def name(self) -> str:
        return 'Start Live Stream'

    def on_change(self):
        pass

    async def async_press(self) -> None:
        await self.hass.async_add_executor_job(self._gateway.start_stream, self._device)
