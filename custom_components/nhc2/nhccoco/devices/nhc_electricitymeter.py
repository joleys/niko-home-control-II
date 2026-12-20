from .device import CoCoDevice

# FOR EVALUATION: all properties of the digital (P1) electricity meter are stream-only
# (HasStatus "false", HasStream "true"): their values only arrive on a live stream. The
# integration only LISTENS to the controller's own stream for this meter and never starts
# one of its own.


class CocoNhcElectricitymeter(CoCoDevice):
    """Digital electricity meter (P1 port), read from the controller's live stream."""

    def __init__(self, json: dict):
        super().__init__(json)
        # Values only arrive while the controller streams the meter: until the first value,
        # and again once the stream goes silent, the meter counts as unavailable.
        self._stream_alive = False

    @property
    def is_online(self) -> bool:
        return self._online and self._stream_alive

    def supports(self, property_key: str) -> bool:
        return self.has_property(property_key)

    def value(self, property_key: str) -> float | None:
        value = self.extract_property_value(property_key)
        if value in (None, ''):
            return None
        try:
            return float(value)
        except ValueError:
            return None

    def mark_stream_alive(self) -> None:
        self._stream_alive = True

    def mark_stream_stale(self) -> None:
        if not self._stream_alive:
            return
        self._stream_alive = False
        for callback in list(self.after_change_callbacks):
            callback()
