"""Home Assistant integration for Aermec VMF-E6."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.storage import Store

from .client import make_client
from .cloud_mqtt import EntityMirror, async_withdraw, settings_from_options
from .const import DOMAIN
from .coordinator import VMFConfigEntry, VMFCoordinator
from .entity import register_panel_device
from .gateway import Gateway
from .modbus_line import acquire_line, release_line

PLATFORMS = [
    Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON,
    Platform.NUMBER, Platform.SWITCH, Platform.SELECT,
]


async def async_setup_entry(hass: HomeAssistant, entry: VMFConfigEntry) -> bool:
    store: Store[dict[str, list[int]]] = Store(hass, 1, f"{DOMAIN}_{entry.entry_id}")
    saved = await store.async_load() or {}
    data = dict(entry.data)
    line = acquire_line(hass, DOMAIN, data, lambda: make_client(data))
    gateway = Gateway(
        lambda: make_client(data), data["slave"], data.get("write_enabled", False), line
    )
    coordinator = VMFCoordinator(hass, entry, gateway, store, saved)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        # Panel first: child devices reference it through via_device_id.
        register_panel_device(hass, entry, coordinator)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        release_line(hass, DOMAIN, data)
        raise
    entry.async_on_unload(lambda: release_line(hass, DOMAIN, data))
    if (mqtt_settings := settings_from_options(entry.options)) is not None:
        mirror = EntityMirror(hass, entry, DOMAIN, mqtt_settings)
        await mirror.async_start()
        entry.async_on_unload(mirror.async_stop)
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: VMFConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Allow deleting a device only if its address is no longer in use."""
    coordinator = entry.runtime_data
    prefix = entry.entry_id
    live = {prefix}
    live |= {f"{prefix}_fan_{unit}" for unit in coordinator.fans}
    live |= {f"{prefix}_outdoor_{unit}" for unit in coordinator.outdoors}
    live |= {f"{prefix}_mzc_{unit}" for unit in coordinator.mzc}
    return not any(
        domain == DOMAIN and identifier in live
        for domain, identifier in device_entry.identifiers
    )


async def async_unload_entry(hass: HomeAssistant, entry: VMFConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the mirrored entities from the remote Home Assistant."""
    if (settings := settings_from_options(entry.options)) is not None:
        await async_withdraw(hass, entry.entry_id, DOMAIN, settings)
