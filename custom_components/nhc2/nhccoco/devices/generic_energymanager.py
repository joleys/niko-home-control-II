from ..const import PROPERTY_ENABLED, PROPERTY_ENABLED_VALUE_FALSE, PROPERTY_ENABLED_VALUE_TRUE, PROPERTY_STATUS, \
    PROPERTY_STATUS_REASON
from .device import CoCoDevice


class CocoGenericEnergymanager(CoCoDevice):
    @property
    def status(self) -> str | None:
        return self.extract_property_value(PROPERTY_STATUS) or None

    @property
    def possible_status(self) -> list | None:
        return self.extract_property_definition_description_choices(PROPERTY_STATUS)

    @property
    def supports_status(self) -> bool:
        return self.has_property(PROPERTY_STATUS)

    @property
    def status_reason(self) -> str | None:
        return self.extract_property_value(PROPERTY_STATUS_REASON) or None

    @property
    def supports_status_reason(self) -> bool:
        return self.has_property(PROPERTY_STATUS_REASON)

    @property
    def is_enabled(self) -> bool:
        return self.extract_property_value(PROPERTY_ENABLED) == PROPERTY_ENABLED_VALUE_TRUE

    @property
    def supports_enabled(self) -> bool:
        return self.has_property(PROPERTY_ENABLED)

    def set_enabled(self, gateway, enabled: bool):
        gateway.add_device_control(
            self.uuid, PROPERTY_ENABLED, PROPERTY_ENABLED_VALUE_TRUE if enabled else PROPERTY_ENABLED_VALUE_FALSE
        )
