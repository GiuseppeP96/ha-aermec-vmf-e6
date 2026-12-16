"""Experimental fan-coil forced mode selector."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import VMFEntity, add_dynamic
from .gateway import GatewayError

OPTIONS = ["Locale", "Spento", "Automatico", "Velocità 1", "Velocità 2", "Velocità 3", "Ausiliario"]

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: VMFConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    if not entry.data.get("write_enabled", False):
        return
    coordinator = entry.runtime_data

    def factory(kind: str, unit: int) -> list[Entity]:
        return [ForcedMode(coordinator, unit)] if kind == "fan" else []

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class ForcedMode(VMFEntity, SelectEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = OPTIONS

    def __init__(self, coordinator: VMFCoordinator, unit: int) -> None:
        super().__init__(coordinator, "fan", unit, "forced_mode")

    @property
    def current_option(self) -> str | None:
        value = self.raw_value
        return OPTIONS[value] if isinstance(value, int) and 0 <= value < len(OPTIONS) else None

    async def async_select_option(self, option: str) -> None:
        if option not in OPTIONS:
            raise HomeAssistantError("Invalid mode")
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, OPTIONS.index(option))
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Outcome uncertain; check the panel: {err}") from err
        await self.coordinator.async_request_refresh()
