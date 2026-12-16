"""Diagnostics for VMF-E6, with connection details redacted."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import VMFConfigEntry

TO_REDACT = {"host", "serial_port", "unique_id", "title", "name"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VMFConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    breaker = coordinator.breaker
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "polling": {
            "update_interval": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval else None
            ),
            "last_update_success": coordinator.last_update_success,
            "suspended": breaker.tripped,
            "consecutive_failures": breaker.failures,
            "failure_limit": breaker.limit,
        },
        "units": {
            "fans": sorted(coordinator.fans),
            "outdoors": sorted(coordinator.outdoors),
            "mzc": sorted(coordinator.mzc),
        },
        "data": coordinator.data,
    }
