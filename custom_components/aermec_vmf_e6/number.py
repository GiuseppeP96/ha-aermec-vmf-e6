"""Experimental individual fan-coil setpoints."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .entity import VMFEntity, add_dynamic
from .gateway import GatewayError

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    if not entry.data.get("write_enabled", False):
        return
    coordinator = entry.runtime_data

    def factory(kind, unit):
        if kind != "fan":
            return []
        return [
            Setpoint(coordinator, unit, "heat_setpoint", "Setpoint caldo forzato", 12, 28),
            Setpoint(coordinator, unit, "cool_setpoint", "Setpoint freddo forzato", 17, 33),
        ]

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class Setpoint(VMFEntity, NumberEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, unit, field, name, minimum, maximum):
        super().__init__(coordinator, "fan", unit, field, name)
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum

    @property
    def native_value(self):
        return self.raw_value

    async def async_set_native_value(self, value):
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, value)
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Comando non confermato; verificare il pannello: {err}") from err
        await self.coordinator.async_request_refresh()
