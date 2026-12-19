"""Serialized, rate-limited VMF-E6 Modbus access."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from .modbus_line import ModbusLine
from .protocol import (
    FC_FIELDS, OUTDOOR_FIELDS, MZC_FIELDS, active_units, decode,
    validate_configuration,
)


# The panel needs a pause between two requests.
MIN_GAP = 0.150


class GatewayError(Exception):
    """An unsuccessful Modbus transaction."""


class ResponseError(GatewayError):
    """A Modbus exception response."""


class Gateway:
    def __init__(
        self, factory: Callable[[], Any], slave: int, write_enabled: bool = False,
        line: ModbusLine | None = None,
    ) -> None:
        if not 1 <= slave <= 247:
            raise ValueError("Invalid Modbus address")
        # `line` is shared by every gateway on the same physical bus.
        self.line = line if line is not None else ModbusLine(factory)
        self.slave = slave
        self.write_enabled = write_enabled
        self.lock = asyncio.Lock()

    @property
    def client(self) -> Any:
        return self.line.client

    async def _request(self, method: str, address: int, **kwargs: Any) -> Any:
        loop = asyncio.get_running_loop()
        line = self.line
        async with line.lock:
            if line.last_end is not None:
                await asyncio.sleep(max(0, MIN_GAP - (loop.time() - line.last_end)))
            try:
                client = line.get_client()
                if not client.connected and not await client.connect():
                    raise GatewayError("Connection failed")
                response = await getattr(client, method)(
                    address, device_id=self.slave, **kwargs
                )
                if response is None:
                    raise GatewayError("Missing response")
            except asyncio.CancelledError:
                line.discard()
                raise
            except Exception as err:
                line.discard()
                raise GatewayError(f"{method} {address}: {err}") from err
            finally:
                line.last_end = loop.time()
        if response.isError():
            raise ResponseError(f"{method} {address}: {response}")
        return response

    async def _registers(self, address: int, count: int) -> list[int]:
        response = await self._request("read_holding_registers", address, count=count)
        values = list(response.registers)
        if len(values) != count:
            raise GatewayError(f"Incomplete registers at {address}")
        return values

    async def _coils(self, address: int, count: int) -> list[bool]:
        response = await self._request("read_coils", address, count=count)
        if len(response.bits) < count:
            raise GatewayError(f"Incomplete coils at {address}")
        return list(response.bits[:count])

    async def scan(self) -> dict[str, Any]:
        """Read topology and positive active indicators without changing configuration."""
        async with self.lock:
            registers = await self._registers(0, 74)
            zones = await self._registers(1286, 5)
            bits = await self._coils(102, 94)
            validate_configuration(registers, zones)
            fan, mzc = active_units(bits)
            return {
                "config": registers,
                "zone_counts": zones,
                "active_fan": fan,
                "active_mzc": mzc,
            }

    async def snapshot(
        self, fans: set[int], outdoors: set[int], mzc: set[int]
    ) -> dict[str, Any]:
        """Read only groups relevant to identified or explicitly confirmed units."""
        async with self.lock:
            result: dict[str, Any] = {"fan": {}, "outdoor": {}, "mzc": {}, "system": {}}
            requested = bool(fans or outdoors or mzc)
            fields_read = 0
            for name, units, fields in (
                ("fan", fans, FC_FIELDS),
                ("outdoor", outdoors, OUTDOOR_FIELDS),
                ("mzc", mzc, MZC_FIELDS),
            ):
                for unit in units:
                    result[name][unit] = {}
                if not units:
                    continue
                first, last = min(units), max(units)
                for field, base in fields.items():
                    try:
                        values = await self._registers(base + first - 1, last - first + 1)
                    except ResponseError:
                        continue
                    for unit in units:
                        result[name][unit][field] = decode(field, values[unit - first])
                    fields_read += 1
            if requested and not fields_read:
                # Every group was refused: treat as a failed cycle, not as empty data.
                raise GatewayError("No register group could be read")
            return result

    async def probe(self) -> bool:
        """One minimal read to test whether the line, gateway and panel answer.

        A Modbus exception response still proves that the panel is reachable.
        Returns True if something answered, False on any transport failure.
        """
        async with self.lock:
            try:
                await self._registers(0, 1)
            except ResponseError:
                return True
            except GatewayError:
                return False
            return True

    async def write_fc(self, unit: int, field: str, value: Any) -> None:
        """Write only an individual FC override or its documented setpoints."""
        if not self.write_enabled:
            raise GatewayError("Writes are disabled")
        if not isinstance(unit, int) or isinstance(unit, bool) or not 1 <= unit <= 64:
            raise ValueError("Invalid fan coil address")
        if field == "forced_mode":
            if type(value) is not int or not 0 <= value <= 6:
                raise ValueError("Invalid forced mode")
            raw = value
        elif field == "forced_setpoint":
            if type(value) is not bool:
                raise ValueError("Invalid forced setpoint flag")
            raw = int(value)
        elif field in ("heat_setpoint", "cool_setpoint"):
            if isinstance(value, bool) or not isinstance(value, (float, int)):
                raise ValueError("Invalid setpoint")
            raw = round(value * 10)
            low, high = (120, 280) if field == "heat_setpoint" else (170, 330)
            if not low <= raw <= high or abs(raw / 10 - value) > 0.00001:
                raise ValueError("Setpoint is outside the documented range or step")
        else:
            raise ValueError("Unsupported field")
        async with self.lock:
            await self._request("write_register", FC_FIELDS[field] + unit - 1, value=raw)

    def close(self) -> None:
        self.line.discard()
