"""Shared entity metadata and dynamic discovery."""
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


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
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{coordinator.entry.entry_id}_{kind}_{unit}")},
                name=label, manufacturer="Aermec", via_device=panel_id,
            )

    @property
    def raw_value(self):
        return self.coordinator.data.get(self.kind, {}).get(self.unit, {}).get(self.field)

    @property
    def available(self):
        return super().available and self.raw_value is not None
