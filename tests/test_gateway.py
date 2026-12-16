"""Offline protocol and gateway tests without Home Assistant."""
import asyncio
import importlib
import pathlib
import sys
import time
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "aermec_vmf_e6"
package = types.ModuleType("vmf_test")
package.__path__ = [str(ROOT)]
sys.modules["vmf_test"] = package
protocol = importlib.import_module("vmf_test.protocol")
gateway = importlib.import_module("vmf_test.gateway")


class Response:
    def __init__(self, registers=None, bits=None, error=False):
        self.registers = registers or []
        self.bits = bits or []
        self.error = error

    def isError(self):
        return self.error


class Client:
    def __init__(self):
        self.connected = False
        self.calls = []
        self.short = False
        self.error_address = None

    async def connect(self):
        self.connected = True
        return True

    def close(self):
        self.connected = False

    async def read_holding_registers(self, address, **kwargs):
        self.calls.append((time.monotonic(), "read", address, kwargs))
        count = kwargs["count"]
        if address == self.error_address:
            return Response(error=True)
        values = [0] * count
        if address == 0:
            values[5] = 2
            values[8] = 1
            values[15] = 1
        if self.short:
            values.pop()
        return Response(registers=values)

    async def read_coils(self, address, **kwargs):
        self.calls.append((time.monotonic(), "coils", address, kwargs))
        bits = [False] * kwargs["count"]
        bits[2] = True
        bits[63] = True
        bits[64 + 7] = True
        return Response(bits=bits)

    async def write_register(self, address, **kwargs):
        self.calls.append((time.monotonic(), "write", address, kwargs))
        return Response()


class ProtocolTest(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(protocol.parse_units("2, 64,2", 64), {2, 64})
        self.assertEqual(protocol.parse_units("", 64), set())
        for value in ("0", "65", "1,,2", "x"):
            with self.assertRaises(ValueError):
                protocol.parse_units(value, 64)

    def test_signed_temperature(self):
        self.assertEqual(protocol.signed_tenths(0xFFF6), -1.0)
        self.assertEqual(protocol.decode("temperature", 225), 22.5)

    def test_topology_scan_schedule(self):
        cycles = [c for c in range(25) if protocol.should_scan(c)]
        self.assertEqual(cycles, [0, 10, 20])
        self.assertEqual([c for c in range(6) if protocol.should_scan(c, 2)], [0, 2, 4])

    def test_failure_breaker_trips_once_and_needs_reset(self):
        breaker = protocol.FailureBreaker(limit=3)
        self.assertEqual([breaker.record_failure() for _ in range(2)], [False, False])
        self.assertFalse(breaker.tripped)
        self.assertTrue(breaker.record_failure())
        self.assertTrue(breaker.tripped)
        self.assertFalse(breaker.record_failure())
        breaker.record_success()
        self.assertTrue(breaker.tripped)
        breaker.reset()
        self.assertFalse(breaker.tripped)
        self.assertEqual(breaker.failures, 0)

    def test_failure_breaker_success_resets_counter(self):
        breaker = protocol.FailureBreaker(limit=3)
        breaker.record_failure()
        breaker.record_failure()
        breaker.record_success()
        self.assertEqual(breaker.failures, 0)
        breaker.record_failure()
        breaker.record_failure()
        self.assertFalse(breaker.tripped)
        with self.assertRaises(ValueError):
            protocol.FailureBreaker(limit=0)

    def test_incomplete_coils(self):
        with self.assertRaises(ValueError):
            protocol.active_units([False] * 93)


class GatewayTest(unittest.IsolatedAsyncioTestCase):
    async def test_scan_is_read_only_and_preserves_sparse_indices(self):
        client = Client()
        gw = gateway.Gateway(lambda: client, 1)
        result = await gw.scan()
        self.assertEqual(result["active_fan"], {3, 64})
        self.assertEqual(result["active_mzc"], {8})
        self.assertEqual(result["config"][15], 1)
        self.assertEqual([call[1] for call in client.calls], ["read", "read", "coils"])
        for before, after in zip(client.calls, client.calls[1:]):
            self.assertGreaterEqual(after[0] - before[0], 0.145)

    async def test_incomplete_response_is_not_empty_topology(self):
        client = Client()
        client.short = True
        gw = gateway.Gateway(lambda: client, 1)
        with self.assertRaises(gateway.GatewayError):
            await gw.scan()

    async def test_snapshot_keeps_failed_field_unavailable(self):
        client = Client()
        client.error_address = 224
        gw = gateway.Gateway(lambda: client, 1)
        result = await gw.snapshot({3, 64}, set(), set())
        self.assertNotIn("temperature", result["fan"][3])
        self.assertNotIn("temperature", result["fan"][64])
        self.assertEqual(result["fan"][3]["season"], 0)
        self.assertIn(("read", 224), [(call[1], call[2]) for call in client.calls])

    async def test_writes_disabled_and_validated(self):
        client = Client()
        gw = gateway.Gateway(lambda: client, 1)
        with self.assertRaises(gateway.GatewayError):
            await gw.write_fc(1, "heat_setpoint", 20.0)
        self.assertEqual(client.calls, [])
        gw.write_enabled = True
        with self.assertRaises(ValueError):
            await gw.write_fc(1, "heat_setpoint", 29.0)
        with self.assertRaises(ValueError):
            await gw.write_fc(1, "forced_mode", 7)
        self.assertEqual(client.calls, [])
        await gw.write_fc(3, "heat_setpoint", 20.5)
        self.assertEqual(client.calls[0][2], 736)
        self.assertEqual(client.calls[0][3]["value"], 205)


if __name__ == "__main__":
    unittest.main()
