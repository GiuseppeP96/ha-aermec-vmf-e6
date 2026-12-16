"""Home Assistant integration for Aermec VMF-E6."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from pymodbus.client import AsyncModbusSerialClient, AsyncModbusTcpClient
from pymodbus.framer import FramerType
from homeassistant.const import Platform
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .entity import register_panel_device
from .gateway import Gateway, GatewayError
from .protocol import FailureBreaker, parse_units, probe_delay, should_scan

PLATFORMS = [
    Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON,
    Platform.NUMBER, Platform.SWITCH, Platform.SELECT,
]
_LOGGER = logging.getLogger(__name__)


def make_client(data):
    if data["transport"] == "serial":
        return AsyncModbusSerialClient(
            port=data["serial_port"], baudrate=data["baudrate"], bytesize=8,
            parity="N", stopbits=2, timeout=3, retries=0,
        )
    kwargs = {"host": data["host"], "port": data["port"], "timeout": 3, "retries": 0}
    if data["transport"] == "rtu_tcp":
        kwargs["framer"] = FramerType.RTU
    return AsyncModbusTcpClient(**kwargs)


class VMFCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, gateway, store, saved):
        super().__init__(
            hass, _LOGGER, name=entry.title, config_entry=entry,
            update_interval=timedelta(seconds=entry.data["interval"]),
        )
        self.entry = entry
        self.gateway = gateway
        self.store = store
        self.observed_fans = set(saved.get("fans", []))
        self.observed_mzc = set(saved.get("mzc", []))
        self.fans = self.observed_fans | parse_units(entry.data.get("fans", ""), 64)
        self.outdoors = parse_units(entry.data.get("outdoors", ""), 4)
        self.mzc = self.observed_mzc | parse_units(entry.data.get("mzc", ""), 30)
        self.topology = None
        self._cycle = 0
        self.breaker = FailureBreaker()
        self._probe_attempt = 0
        self._cancel_probe = None

    def _schedule_probe(self):
        self._cancel_probe_timer()
        delay = probe_delay(self._probe_attempt)
        _LOGGER.info("VMF-E6: next automatic recovery probe in %s s", delay)
        self._cancel_probe = async_call_later(self.hass, delay, self._async_probe)

    def _cancel_probe_timer(self):
        if self._cancel_probe is not None:
            self._cancel_probe()
            self._cancel_probe = None

    async def _async_probe(self, _now):
        """Single minimal read while suspended; resume only if the panel answers."""
        self._cancel_probe_timer()
        if not self.breaker.tripped:
            return
        if await self.gateway.probe():
            _LOGGER.info("VMF-E6: panel answers again, resuming polling")
            await self.async_restart_scan()
        else:
            self._probe_attempt += 1
        if self.breaker.tripped:
            self._schedule_probe()

    async def async_shutdown(self):
        self._cancel_probe_timer()
        await super().async_shutdown()

    async def _async_update_data(self):
        if self.breaker.tripped:
            # Defensive: manual refresh requests must not touch the bus while suspended.
            raise UpdateFailed("Letture sospese dopo troppi errori: usare 'Riavvia scansione'")
        try:
            async with asyncio.timeout(120):
                # The topology is re-read on the first cycle, every N cycles, or
                # whenever no valid copy is held; other cycles poll values only.
                if self.topology is None or should_scan(self._cycle):
                    topology = await self.gateway.scan()
                else:
                    topology = self.topology
                self._cycle += 1
                observed_fans = self.observed_fans | topology["active_fan"]
                observed_mzc = self.observed_mzc | topology["active_mzc"]
                fans = observed_fans | parse_units(self.entry.data.get("fans", ""), 64)
                mzc = observed_mzc | parse_units(self.entry.data.get("mzc", ""), 30)
                values = await self.gateway.snapshot(fans, self.outdoors, mzc)
                if observed_fans != self.observed_fans or observed_mzc != self.observed_mzc:
                    await self.store.async_save({"fans": sorted(observed_fans), "mzc": sorted(observed_mzc)})
                self.observed_fans, self.observed_mzc = observed_fans, observed_mzc
                self.fans, self.mzc = fans, mzc
                self.topology = topology
                values["topology"] = topology
                self.breaker.record_success()
                self._probe_attempt = 0
                return values
        except (GatewayError, OSError, ValueError, TimeoutError) as err:
            if self.breaker.record_failure():
                # Stop polling entirely: a dead bus is not hammered until the user restarts.
                self.update_interval = None
                self.topology = None
                _LOGGER.error(
                    "VMF-E6: %s consecutive failed cycles, polling suspended. "
                    "Press 'Riavvia scansione' to resume. Last error: %s",
                    self.breaker.limit, err,
                )
                self._schedule_probe()
                # The coordinator only notifies on the first failure: push the
                # "polling suspended" state to the entities explicitly.
                self.async_update_listeners()
            raise UpdateFailed(f"VMF-E6 communication error: {err}") from err

    async def async_restart_scan(self):
        """Clear the failure state, force a topology re-read and resume polling."""
        self._cancel_probe_timer()
        self.breaker.reset()
        self.topology = None
        self._cycle = 0
        self.update_interval = timedelta(seconds=self.entry.data["interval"])
        await self.async_refresh()


async def async_setup_entry(hass, entry):
    store = Store(hass, 1, f"{DOMAIN}_{entry.entry_id}")
    saved = await store.async_load() or {}
    gateway = Gateway(lambda: make_client(entry.data), entry.data["slave"], entry.data.get("write_enabled", False))
    coordinator = VMFCoordinator(hass, entry, gateway, store, saved)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        # Panel first: child devices reference it through via_device_id.
        register_panel_device(hass, entry, coordinator)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        gateway.close()
        raise
    entry.async_on_unload(gateway.close)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
