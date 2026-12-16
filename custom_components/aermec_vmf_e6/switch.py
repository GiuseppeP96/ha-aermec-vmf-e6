"""Experimental fan-coil setpoint override."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import VMFEntity, add_dynamic
from .gateway import GatewayError

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: VMFConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    if not entry.data.get("write_enabled", False):
        return
    coordinator = entry.runtime_data

    def factory(kind: str, unit: int) -> list[Entity]:
        return [Override(coordinator, unit)] if kind == "fan" else []

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class Override(VMFEntity, SwitchEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: VMFCoordinator, unit: int) -> None:
        super().__init__(coordinator, "fan", unit, "forced_setpoint")

    @property
    def is_on(self) -> bool | None:
        value = self.raw_value
        return bool(value == 1) if value in (0, 1) else None

    async def _set(self, enabled: bool) -> None:
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, enabled)
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Outcome uncertain; check the panel: {err}") from err
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
