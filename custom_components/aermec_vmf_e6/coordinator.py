"""Coordinator: polling, topology scan, failure breaker, recovery probe, repair issue."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_FAILURE_LIMIT,
    DEFAULT_SCAN_EVERY,
    DOMAIN,
    ISSUE_POLLING_SUSPENDED,
    OPT_FAILURE_LIMIT,
    OPT_SCAN_EVERY,
)
from .gateway import Gateway, GatewayError
from .protocol import FailureBreaker, parse_units, probe_delay, should_scan

_LOGGER = logging.getLogger(__name__)

type VMFConfigEntry = ConfigEntry[VMFCoordinator]


class VMFCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the panel; topology is re-read periodically, values every cycle."""

    config_entry: VMFConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VMFConfigEntry,
        gateway: Gateway,
        store: Store[dict[str, Any]],
        saved: dict[str, Any],
    ) -> None:
        super().__init__(
            hass, _LOGGER, name=entry.title, config_entry=entry,
            update_interval=timedelta(seconds=entry.data["interval"]),
        )
        self.entry = entry
        self.gateway = gateway
        self.store = store
        self.scan_every: int = int(entry.options.get(OPT_SCAN_EVERY, DEFAULT_SCAN_EVERY))
        self.observed_fans: set[int] = set(saved.get("fans", []))
        self.observed_mzc: set[int] = set(saved.get("mzc", []))
        self.fans: set[int] = self.observed_fans | parse_units(entry.data.get("fans", ""), 64)
        self.outdoors: set[int] = parse_units(entry.data.get("outdoors", ""), 4)
        self.mzc: set[int] = self.observed_mzc | parse_units(entry.data.get("mzc", ""), 30)
        self.topology: dict[str, Any] | None = None
        self._cycle = 0
        self.breaker = FailureBreaker(
            int(entry.options.get(OPT_FAILURE_LIMIT, DEFAULT_FAILURE_LIMIT))
        )
        self._probe_attempt = 0
        self._cancel_probe: Callable[[], None] | None = None

    @property
    def _issue_id(self) -> str:
        return f"{ISSUE_POLLING_SUSPENDED}_{self.entry.entry_id}"

    def _raise_issue(self) -> None:
        ir.async_create_issue(
            self.hass, DOMAIN, self._issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_POLLING_SUSPENDED,
            translation_placeholders={"name": self.entry.title},
        )

    def _clear_issue(self) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)

    def _schedule_probe(self) -> None:
        self._cancel_probe_timer()
        delay = probe_delay(self._probe_attempt)
        _LOGGER.info("VMF-E6: next automatic recovery probe in %s s", delay)
        self._cancel_probe = async_call_later(self.hass, delay, self._async_probe)

    def _cancel_probe_timer(self) -> None:
        if self._cancel_probe is not None:
            self._cancel_probe()
            self._cancel_probe = None

    async def _async_probe(self, _now: datetime | None) -> None:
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

    async def async_shutdown(self) -> None:
        self._cancel_probe_timer()
        await super().async_shutdown()

    async def _async_update_data(self) -> dict[str, Any]:
        if self.breaker.tripped:
            # Defensive: manual refresh requests must not touch the bus while suspended.
            raise UpdateFailed("Polling suspended after too many failures: use 'Restart scan'")
        try:
            async with asyncio.timeout(120):
                # The topology is re-read on the first cycle, every N cycles, or
                # whenever no valid copy is held; other cycles poll values only.
                if self.topology is None or should_scan(self._cycle, self.scan_every):
                    topology = await self.gateway.scan()
                else:
                    topology = self.topology
                self._cycle += 1
                observed_fans = self.observed_fans | topology["active_fan"]
                observed_mzc = self.observed_mzc | topology["active_mzc"]
                fans = observed_fans | parse_units(self.entry.data.get("fans", ""), 64)
                mzc = observed_mzc | parse_units(self.entry.data.get("mzc", ""), 30)
                values: dict[str, Any] = await self.gateway.snapshot(fans, self.outdoors, mzc)
                if observed_fans != self.observed_fans or observed_mzc != self.observed_mzc:
                    await self.store.async_save(
                        {"fans": sorted(observed_fans), "mzc": sorted(observed_mzc)}
                    )
                self.observed_fans, self.observed_mzc = observed_fans, observed_mzc
                self.fans, self.mzc = fans, mzc
                self.topology = topology
                values["topology"] = topology
                self.breaker.record_success()
                self._probe_attempt = 0
                self._clear_issue()
                return values
        except (GatewayError, OSError, ValueError, TimeoutError) as err:
            if self.breaker.record_failure():
                # Stop polling entirely: a dead bus is not hammered until the user restarts.
                self.update_interval = None
                self.topology = None
                _LOGGER.error(
                    "VMF-E6: %s consecutive failed cycles, polling suspended. "
                    "Press 'Restart scan' to resume. Last error: %s",
                    self.breaker.limit, err,
                )
                self._raise_issue()
                self._schedule_probe()
                # The coordinator only notifies on the first failure: push the
                # "polling suspended" state to the entities explicitly.
                self.async_update_listeners()
            raise UpdateFailed(f"VMF-E6 communication error: {err}") from err

    async def async_restart_scan(self) -> None:
        """Clear the failure state, force a topology re-read and resume polling."""
        self._cancel_probe_timer()
        self.breaker.reset()
        self.topology = None
        self._cycle = 0
        self.update_interval = timedelta(seconds=self.entry.data["interval"])
        await self.async_refresh()
