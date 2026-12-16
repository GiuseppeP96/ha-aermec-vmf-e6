"""VMF-E6 register addresses and conservative discovery helpers."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

MAX_FANCOILS = 64
MAX_MZC = 5
ZONES_PER_MZC = 6
MAX_OUTDOOR = 4

# Register groups are indexed by address, rather than by unit.
FC_FIELDS = {
    "season": 158, "temperature": 222, "regulation_setpoint": 286,
    "demand": 350, "fan_mode": 414, "water_temperature": 478,
    "alarm": 542, "forced_mode": 606, "forced_setpoint": 670,
    "heat_setpoint": 734, "cool_setpoint": 798,
}
OUTDOOR_FIELDS = {
    "enabled": 74, "hours": 78, "cool_setpoint": 82,
    "heat_setpoint": 86, "state": 130, "season": 134,
    "water_out": 138, "water_in": 142, "air_temperature": 146,
    "demand": 150, "setpoint": 154,
}
MZC_FIELDS = {
    "season": 926, "temperature": 956, "regulation_setpoint": 986,
    "demand": 1016, "mode": 1046, "water_temperature": 1076,
    "alarm": 1106, "forced_mode": 1136, "forced_setpoint": 1166,
    "heat_setpoint": 1196, "cool_setpoint": 1226,
}
TEMPERATURE_FIELDS = {
    "temperature", "regulation_setpoint", "water_temperature",
    "heat_setpoint", "cool_setpoint", "water_out", "water_in",
    "air_temperature", "setpoint",
}


TOPOLOGY_SCAN_EVERY = 10


def should_scan(cycle: int, every: int = TOPOLOGY_SCAN_EVERY) -> bool:
    """Scan the topology on the first cycle and then once every `every` cycles."""
    return cycle % every == 0


FAILURE_LIMIT = 5
# Seconds before each automatic recovery probe after polling is suspended.
# The last value repeats, so the probe never runs more often than hourly.
PROBE_DELAYS = (300, 900, 1800, 3600)


def probe_delay(attempt: int, delays: tuple[int, ...] = PROBE_DELAYS) -> int:
    """Delay before probe number `attempt` (0-based), capped at the last value."""
    if attempt < 0:
        raise ValueError("Attempt must not be negative")
    return delays[min(attempt, len(delays) - 1)]


class FailureBreaker:
    """Suspend polling after too many consecutive failed update cycles.

    Only whole-cycle failures count (connection, timeout, malformed topology);
    a single unreadable register group does not. Once tripped it stays tripped
    until reset() is called explicitly, so a dead bus is not hammered forever.
    """

    def __init__(self, limit: int = FAILURE_LIMIT) -> None:
        if limit < 1:
            raise ValueError("Failure limit must be at least 1")
        self.limit = limit
        self.failures = 0
        self.tripped = False

    def record_failure(self) -> bool:
        """Register a failed cycle; return True only when this call trips the breaker."""
        if self.tripped:
            return False
        self.failures += 1
        if self.failures >= self.limit:
            self.tripped = True
            return True
        return False

    def record_success(self) -> None:
        if not self.tripped:
            self.failures = 0

    def reset(self) -> None:
        self.failures = 0
        self.tripped = False


def parse_units(value: str, maximum: int) -> set[int]:
    """Parse a comma-separated list of explicitly confirmed addresses."""
    result: set[int] = set()
    if not value.strip():
        return result
    for item in value.split(","):
        number = int(item.strip())
        if not 1 <= number <= maximum:
            raise ValueError(f"Unit address must be between 1 and {maximum}")
        result.add(number)
    return result


def signed_tenths(raw: int) -> float:
    """Decode assumed signed 16-bit tenths; verify representation on hardware."""
    return (raw - 65536 if raw & 0x8000 else raw) / 10


def decode(field: str, raw: int) -> float | int | None:
    if field in TEMPERATURE_FIELDS:
        value = signed_tenths(raw)
        # 999 is a documented upper bound, not a documented missing-value code.
        return value if -100 <= value <= 99.9 else None
    return raw


def active_units(bits: Sequence[bool]) -> tuple[set[int], set[int]]:
    """An active bit is positive evidence only, never proof of absence."""
    if len(bits) < 94:
        raise ValueError("Incomplete active-unit coil response")
    return (
        {index + 1 for index, active in enumerate(bits[:64]) if active},
        {index + 1 for index, active in enumerate(bits[64:94]) if active},
    )


def validate_configuration(registers: list[int], zones: list[int]) -> None:
    if len(registers) != 74 or len(zones) != 5:
        raise ValueError("Incomplete topology registers")
    for address, maximum in ((5, 64), (8, 64), (9, 5), (15, 4), (69, 8), (70, 4)):
        if not 0 <= registers[address] <= maximum:
            raise ValueError(f"Invalid topology register {address}")
    if any(value not in (0, 1) for value in registers[39:43] + registers[65:68] + [registers[10], registers[73]]):
        raise ValueError("Invalid topology enable flag")
    if any(not 0 <= value <= 6 for value in zones):
        raise ValueError("Invalid MZC zone count")
