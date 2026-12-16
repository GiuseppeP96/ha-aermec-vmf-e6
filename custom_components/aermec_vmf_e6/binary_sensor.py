"""Diagnostic binary sensors for the VMF-E6."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import VMFEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([PollingSuspended(entry.runtime_data)])


class PollingSuspended(VMFEntity, BinarySensorEntity):
    """On when too many consecutive failures stopped the polling."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator):
        super().__init__(coordinator, "system", 0, "polling_suspended", "Letture sospese")

    @property
    def available(self):
        # Must stay visible while polling is suspended and updates are failing.
        return True

    @property
    def is_on(self):
        return self.coordinator.breaker.tripped

    @property
    def extra_state_attributes(self):
        breaker = self.coordinator.breaker
        return {"consecutive_failures": breaker.failures, "failure_limit": breaker.limit}
