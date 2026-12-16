"""Shared entity metadata and dynamic discovery."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import VMFConfigEntry, VMFCoordinator


def find_device(
    registry: dr.DeviceRegistry, identifier: tuple[str, str], entry_id: str
) -> dr.DeviceEntry | None:
    """Look up a device by identifier, using the non-deprecated API when available."""
    by_identifier = getattr(registry, "async_get_device_by_identifier", None)
    if by_identifier is not None:
        found: dr.DeviceEntry | None = by_identifier(identifier, entry_id)
        return found
    return registry.async_get_device(identifiers={identifier})


def panel_device(coordinator: VMFCoordinator) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.entry.entry_id)},
        name=coordinator.entry.title, manufacturer="Aermec", model="VMF-E6",
    )


def register_panel_device(
    hass: HomeAssistant, entry: VMFConfigEntry, coordinator: VMFCoordinator
) -> None:
    """Register the panel first, so child devices can reference its id."""
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **panel_device(coordinator)
    )


def add_dynamic(
    coordinator: VMFCoordinator,
    async_add_entities: AddEntitiesCallback,
    factory: Callable[[str, int], list[Entity]],
) -> Callable[[], None]:
    """Add newly observed addresses without removing entities on an outage."""
    added: set[tuple[str, int]] = set()

    def discover() -> None:
        for kind, units in (
            ("fan", coordinator.fans),
            ("outdoor", coordinator.outdoors),
            ("mzc", coordinator.mzc),
        ):
            for unit in sorted(units):
                key = (kind, unit)
                if key not in added:
                    entities = factory(kind, unit)
                    if entities:
                        added.add(key)
                        async_add_entities(entities)

    discover()
    return coordinator.async_add_listener(discover)


class VMFEntity(CoordinatorEntity[VMFCoordinator]):
    """Base entity; the translation key is the register field name."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VMFCoordinator, kind: str, unit: int, field: str) -> None:
        super().__init__(coordinator)
        self.kind, self.unit, self.field = kind, unit, field
        self._attr_translation_key = field
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{kind}_{unit}_{field}"
        panel_id = (DOMAIN, coordinator.entry.entry_id)
        if kind == "system":
            self._attr_device_info = panel_device(coordinator)
        else:
            label = {"fan": "Fancoil", "outdoor": "Unità esterna", "mzc": "Zona MZC"}[kind]
            if kind == "mzc":
                label = f"MZC {(unit - 1) // 6 + 1} zona {(unit - 1) % 6 + 1}"
            else:
                label = f"{label} {unit}"
            info = DeviceInfo(
                identifiers={(DOMAIN, f"{coordinator.entry.entry_id}_{kind}_{unit}")},
                name=label, manufacturer="Aermec",
            )
            parent = find_device(
                dr.async_get(coordinator.hass), panel_id, coordinator.entry.entry_id
            )
            if parent is not None:
                info["via_device_id"] = parent.id
            self._attr_device_info = info

    @property
    def raw_value(self) -> Any:
        return self.coordinator.data.get(self.kind, {}).get(self.unit, {}).get(self.field)

    @property
    def available(self) -> bool:
        return super().available and self.raw_value is not None
