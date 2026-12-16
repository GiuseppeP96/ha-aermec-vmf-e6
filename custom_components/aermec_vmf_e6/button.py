"""Manual restart of the VMF-E6 topology scan."""
from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import VMFEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RestartScan(entry.runtime_data)])


class RestartScan(VMFEntity, ButtonEntity):
    """Clear the failure state, re-read the topology and resume polling."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator):
        super().__init__(coordinator, "system", 0, "restart_scan", "Riavvia scansione")

    @property
    def available(self):
        # Must stay usable while polling is suspended and updates are failing.
        return True

    async def async_press(self):
        await self.coordinator.async_restart_scan()
