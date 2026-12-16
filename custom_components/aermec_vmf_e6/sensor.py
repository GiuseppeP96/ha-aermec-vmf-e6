"""VMF-E6 read-only sensors."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from .entity import VMFEntity, add_dynamic

T = UnitOfTemperature.CELSIUS
TEMP = SensorDeviceClass.TEMPERATURE
FAN = (
    ("temperature", "Temperatura ambiente", T, TEMP),
    ("regulation_setpoint", "Setpoint di regolazione", T, TEMP),
    ("water_temperature", "Temperatura acqua", T, TEMP),
    ("demand", "Potenza termostato", PERCENTAGE, None),
    ("season", "Stagione", None, None),
    ("fan_mode", "Modo ventilatore effettivo", None, None),
    ("alarm", "Codice allarme", None, None),
)
OUTDOOR = (
    ("water_out", "Temperatura uscita acqua", T, TEMP),
    ("water_in", "Temperatura ingresso acqua", T, TEMP),
    ("air_temperature", "Temperatura aria esterna", T, TEMP),
    ("setpoint", "Setpoint effettivo", T, TEMP),
    ("demand", "Potenza termostato", PERCENTAGE, None),
    ("hours", "Ore di lavoro", UnitOfTime.HOURS, None),
    ("enabled", "Abilitazione", None, None),
    ("state", "Stato", None, None),
    ("season", "Stagione", None, None),
)
MZC = (
    ("temperature", "Temperatura ambiente", T, TEMP),
    ("regulation_setpoint", "Setpoint di regolazione", T, TEMP),
    ("water_temperature", "Temperatura acqua", T, TEMP),
    ("demand", "Potenza termostato", PERCENTAGE, None),
    ("mode", "Stato effettivo", None, None),
    ("season", "Stagione", None, None),
    ("alarm", "Codice allarme", None, None),
)
SYSTEM = (
    (5, "Fancoil configurati"), (8, "Fancoil riconosciuti"),
    (9, "MZC configurati"), (15, "Unità esterne configurate"),
    (10, "ACS abilitata"), (39, "EXP 1 abilitata"), (40, "EXP 2 abilitata"),
    (41, "EXP 3 abilitata"), (42, "EXP 4 abilitata"),
    (65, "EXP circolatore 1 abilitata"), (66, "EXP circolatore 2 abilitata"),
    (67, "EXP circolatore 3 abilitata"), (69, "REB fancoil configurati"),
    (70, "REB MZC configurati"), (73, "FHB abilitato"),
)

PARALLEL_UPDATES = 0


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([SystemSensor(coordinator, index, label) for index, label in SYSTEM])
    async_add_entities([ZoneCountSensor(coordinator, index) for index in range(5)])

    def factory(kind, unit):
        definitions = {"fan": FAN, "outdoor": OUTDOOR, "mzc": MZC}[kind]
        return [VMFSensor(coordinator, kind, unit, *definition) for definition in definitions]

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class VMFSensor(VMFEntity, SensorEntity):
    def __init__(self, coordinator, kind, unit, field, label, measurement_unit, device_class):
        super().__init__(coordinator, kind, unit, field, label)
        self._attr_native_unit_of_measurement = measurement_unit
        self._attr_device_class = device_class
        if measurement_unit and field != "hours":
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if field == "alarm":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return self.raw_value


class SystemSensor(VMFEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, index, label):
        super().__init__(coordinator, "system", 0, f"config_{index}", label)
        self.index = index

    @property
    def raw_value(self):
        values = self.coordinator.data.get("topology", {}).get("config", [])
        return values[self.index] if len(values) > self.index else None

    @property
    def native_value(self):
        return self.raw_value


class ZoneCountSensor(SystemSensor):
    def __init__(self, coordinator, index):
        VMFEntity.__init__(self, coordinator, "system", 0, f"zone_count_{index}", f"MZC {index + 1} numero zone")
        self.index = index

    @property
    def raw_value(self):
        values = self.coordinator.data.get("topology", {}).get("zone_counts", [])
        return values[self.index] if len(values) > self.index else None
