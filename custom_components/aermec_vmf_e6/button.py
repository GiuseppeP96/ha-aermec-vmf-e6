"""Manual restart of the VMF-E6 topology scan."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import VMFEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: VMFConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([RestartScan(entry.runtime_data)])


class RestartScan(VMFEntity, ButtonEntity):
    """Clear the failure state, re-read the topology and resume polling."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: VMFCoordinator) -> None:
        super().__init__(coordinator, "system", 0, "restart_scan")

    @property
    def available(self) -> bool:
        # Must stay usable while polling is suspended and updates are failing.
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_restart_scan()
