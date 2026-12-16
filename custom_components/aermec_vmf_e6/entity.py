"""Shared entity metadata and dynamic discovery."""
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


def panel_device(coordinator):
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.entry.entry_id)},
        name=coordinator.entry.title, manufacturer="Aermec", model="VMF-E6",
    )


def register_panel_device(hass, entry, coordinator):
    """Register the panel first, so child devices can reference its id."""
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **panel_device(coordinator)
    )


def add_dynamic(coordinator, async_add_entities, factory):
    """Add newly observed addresses without removing entities on an outage."""
    added = set()

    def discover():
        for kind, units in (("fan", coordinator.fans), ("outdoor", coordinator.outdoors), ("mzc", coordinator.mzc)):
            for unit in sorted(units):
                key = (kind, unit)
                if key not in added:
                    entities = factory(kind, unit)
                    if entities:
                        added.add(key)
                        async_add_entities(entities)

    discover()
    return coordinator.async_add_listener(discover)


class VMFEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, kind, unit, field, name):
        super().__init__(coordinator)
        self.kind, self.unit, self.field = kind, unit, field
        self._attr_name = name
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{kind}_{unit}_{field}"
        panel_id = (DOMAIN, coordinator.entry.entry_id)
        if kind == "system":
            self._attr_device_info = DeviceInfo(
                identifiers={panel_id}, name=coordinator.entry.title,
                manufacturer="Aermec", model="VMF-E6",
            )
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
            parent = dr.async_get(coordinator.hass).async_get_device(identifiers={panel_id})
            if parent is not None:
                info["via_device_id"] = parent.id
            self._attr_device_info = info

    @property
    def raw_value(self):
        return self.coordinator.data.get(self.kind, {}).get(self.unit, {}).get(self.field)

    @property
    def available(self):
        return super().available and self.raw_value is not None
