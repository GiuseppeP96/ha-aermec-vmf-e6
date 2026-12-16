"""VMF-E6 read-only sensors."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import VMFEntity, add_dynamic

T = UnitOfTemperature.CELSIUS
TEMP = SensorDeviceClass.TEMPERATURE

# (field, unit of measurement, device class)
type Definition = tuple[str, str | None, SensorDeviceClass | None]

FAN: tuple[Definition, ...] = (
    ("temperature", T, TEMP),
    ("regulation_setpoint", T, TEMP),
    ("water_temperature", T, TEMP),
    ("demand", PERCENTAGE, None),
    ("season", None, None),
    ("fan_mode", None, None),
    ("alarm", None, None),
)
OUTDOOR: tuple[Definition, ...] = (
    ("water_out", T, TEMP),
    ("water_in", T, TEMP),
    ("air_temperature", T, TEMP),
    ("setpoint", T, TEMP),
    ("demand", PERCENTAGE, None),
    ("hours", UnitOfTime.HOURS, None),
    ("enabled", None, None),
    ("state", None, None),
    ("season", None, None),
)
MZC: tuple[Definition, ...] = (
    ("temperature", T, TEMP),
    ("regulation_setpoint", T, TEMP),
    ("water_temperature", T, TEMP),
    ("demand", PERCENTAGE, None),
    ("mode", None, None),
    ("season", None, None),
    ("alarm", None, None),
)
# Indexes of the panel configuration words exposed as diagnostic sensors.
SYSTEM_INDEXES = (5, 8, 9, 15, 10, 39, 40, 41, 42, 65, 66, 67, 69, 70, 73)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: VMFConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([SystemSensor(coordinator, index) for index in SYSTEM_INDEXES])
    async_add_entities([ZoneCountSensor(coordinator, index) for index in range(5)])

    def factory(kind: str, unit: int) -> list[Entity]:
        definitions = {"fan": FAN, "outdoor": OUTDOOR, "mzc": MZC}[kind]
        return [VMFSensor(coordinator, kind, unit, *definition) for definition in definitions]

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class VMFSensor(VMFEntity, SensorEntity):
    def __init__(
        self,
        coordinator: VMFCoordinator,
        kind: str,
        unit: int,
        field: str,
        measurement_unit: str | None,
        device_class: SensorDeviceClass | None,
    ) -> None:
        super().__init__(coordinator, kind, unit, field)
        self._attr_native_unit_of_measurement = measurement_unit
        self._attr_device_class = device_class
        if measurement_unit and field != "hours":
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if field == "alarm":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> Any:
        return self.raw_value


class SystemSensor(VMFEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VMFCoordinator, index: int) -> None:
        super().__init__(coordinator, "system", 0, f"config_{index}")
        self.index = index

    @property
    def raw_value(self) -> Any:
        values = self.coordinator.data.get("topology", {}).get("config", [])
        return values[self.index] if len(values) > self.index else None

    @property
    def native_value(self) -> Any:
        return self.raw_value


class ZoneCountSensor(SystemSensor):
    def __init__(self, coordinator: VMFCoordinator, index: int) -> None:
        VMFEntity.__init__(self, coordinator, "system", 0, f"zone_count_{index}")
        self.index = index

    @property
    def raw_value(self) -> Any:
        values = self.coordinator.data.get("topology", {}).get("zone_counts", [])
        return values[self.index] if len(values) > self.index else None
