"""Experimental fan-coil setpoint override."""
from homeassistant.components.switch import SwitchEntity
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
        return [Override(coordinator, unit)] if kind == "fan" else []

    entry.async_on_unload(add_dynamic(coordinator, async_add_entities, factory))


class Override(VMFEntity, SwitchEntity):
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, unit):
        super().__init__(coordinator, "fan", unit, "forced_setpoint", "Forzatura setpoint")

    @property
    def is_on(self):
        return self.raw_value == 1 if self.raw_value in (0, 1) else None

    async def _set(self, enabled):
        try:
            await self.coordinator.gateway.write_fc(self.unit, self.field, enabled)
        except (GatewayError, ValueError) as err:
            raise HomeAssistantError(f"Esito incerto: verificare il pannello: {err}") from err
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)
