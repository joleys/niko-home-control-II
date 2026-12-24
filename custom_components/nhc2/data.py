"""What the integration keeps in memory for each controller."""
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .coordinator import StatisticsCoordinator
from .nhccoco.coco import CoCo


@dataclass
class Nhc2Data:
    """The runtime data of a config entry."""

    gateway: CoCo
    statistics_coordinator: StatisticsCoordinator
    # What the entry looked like when it was set up, see entry_reload.py
    reload_snapshot: tuple[dict, dict]


type Nhc2ConfigEntry = ConfigEntry[Nhc2Data]
