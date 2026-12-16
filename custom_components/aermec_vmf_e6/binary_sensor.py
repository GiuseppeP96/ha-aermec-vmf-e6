"""Diagnostic binary sensors for the VMF-E6."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import VMFEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: VMFConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PollingSuspended(entry.runtime_data)])


class PollingSuspended(VMFEntity, BinarySensorEntity):
    """On when too many consecutive failures stopped the polling."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: VMFCoordinator) -> None:
        super().__init__(coordinator, "system", 0, "polling_suspended")

    @property
    def available(self) -> bool:
        # Must stay visible while polling is suspended and updates are failing.
        return True

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.breaker.tripped)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        breaker = self.coordinator.breaker
        return {"consecutive_failures": breaker.failures, "failure_limit": breaker.limit}
