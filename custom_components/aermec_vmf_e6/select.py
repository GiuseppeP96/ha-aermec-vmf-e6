"""Experimental fan-coil forced mode selector."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .entity import VMFEntity, add_dynamic
from .gateway import GatewayError

OPTIONS = ["Locale", "Spento", "Automatico", "Velocità 1", "Velocità 2", "Velocità 3", "Ausiliario"]

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    if not entry.data.get("write_enabled", False):
        return
    coordinator = entry.runtime_data
    entry.async_on_unload(add_dynamic(
        coordinator, async_add_entities,
        lambda kind, unit: [ForcedMode(coordinator, unit)] if kind == "fan" else [],
    ))


class ForcedMode(VMFEntity, SelectEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = OPTIONS

    def __init__(self, coordinator, unit):
        super().__init__(coordinator, "fan", unit, "forced_mode", "Modo forzato")

    @property
    def current_option(self):
        value = self.raw_value
        return OPTIONS[value] if isinstance(value, int) and 0 <= value < len(OPTIONS) else None

    async def async_select_option(self, option):
        if option not in OPTIONS:
            raise HomeAssistantError("Modo non valido")
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, OPTIONS.index(option))
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Esito incerto: verificare il pannello: {err}") from err
        await self.coordinator.async_request_refresh()
