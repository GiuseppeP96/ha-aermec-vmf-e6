"""Experimental individual fan-coil setpoints."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature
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
        if kind != "fan":
            return []
        return [
            Setpoint(coordinator, unit, "heat_setpoint", 12, 28),
            Setpoint(coordinator, unit, "cool_setpoint", 17, 33),
        ]

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class Setpoint(VMFEntity, NumberEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    def __init__(
        self, coordinator: VMFCoordinator, unit: int, field: str, minimum: float, maximum: float
    ) -> None:
        super().__init__(coordinator, "fan", unit, field)
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum

    @property
    def native_value(self) -> float | None:
        value: float | None = self.raw_value
        return value

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, value)
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Command not confirmed; check the panel: {err}") from err
        await self.coordinator.async_request_refresh()
