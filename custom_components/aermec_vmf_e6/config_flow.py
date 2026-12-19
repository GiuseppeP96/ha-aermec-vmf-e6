"""Configuration for the VMF-E6."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .cloud_mqtt import MqttOptionsFlow
from .const import (
    DEFAULT_FAILURE_LIMIT,
    DEFAULT_SCAN_EVERY,
    DOMAIN,
    OPT_FAILURE_LIMIT,
    OPT_SCAN_EVERY,
)
from .protocol import parse_units


def settings(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required("name", default=defaults.get("name", "Aermec VMF-E6")): vol.All(str, vol.Length(min=1)),
        vol.Required("transport", default=defaults.get("transport", "tcp")): vol.In(["tcp", "rtu_tcp", "serial"]),
        vol.Required("slave", default=defaults.get("slave", 1)): NumberSelector(
            NumberSelectorConfig(min=1, max=247, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required("interval", default=defaults.get("interval", 60)): vol.All(vol.Coerce(int), vol.Range(min=30, max=3600)),
        vol.Required("write_enabled", default=defaults.get("write_enabled", False)): bool,
        vol.Optional("fans", default=defaults.get("fans", "")): str,
        vol.Optional("outdoors", default=defaults.get("outdoors", "")): str,
        vol.Optional("mzc", default=defaults.get("mzc", "")): str,
    })


def connection(transport: str, defaults: Mapping[str, Any]) -> vol.Schema:
    if transport == "serial":
        return vol.Schema({
            vol.Required("serial_port", default=defaults.get("serial_port", "")): vol.All(str, vol.Length(min=1)),
            vol.Required("baudrate", default=defaults.get("baudrate", 9600)): vol.In([2400, 4800, 9600, 19200]),
        })
    return vol.Schema({
        vol.Required("host", default=defaults.get("host", "")): vol.All(str, vol.Length(min=1)),
        vol.Required("port", default=defaults.get("port", 502)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
    })


async def async_test_connection(data: Mapping[str, Any]) -> str | None:
    """Return None if the panel answers a minimal read, otherwise an error key."""
    from .client import make_client
    from .gateway import Gateway

    gateway = Gateway(lambda: make_client(data), data["slave"])
    try:
        return None if await gateway.probe() else "cannot_connect"
    except Exception:  # noqa: BLE001 - any failure must surface as a form error
        return "cannot_connect"
    finally:
        gateway.close()


def identity(data: Mapping[str, Any]) -> str:
    endpoint = data["serial_port"] if data["transport"] == "serial" else f'{data["host"].lower()}:{data["port"]}'
    return f'{data["transport"]}:{endpoint}:{data["slave"]}'


class VMFOptionsFlow(MqttOptionsFlow):
    """Tune the failure threshold and the topology scan frequency from the UI."""

    async def async_step_polling(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    OPT_FAILURE_LIMIT: int(user_input[OPT_FAILURE_LIMIT]),
                    OPT_SCAN_EVERY: int(user_input[OPT_SCAN_EVERY]),
                }
            )
        options = self.config_entry.options
        schema = vol.Schema({
            vol.Required(
                OPT_FAILURE_LIMIT, default=options.get(OPT_FAILURE_LIMIT, DEFAULT_FAILURE_LIMIT)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
            vol.Required(
                OPT_SCAN_EVERY, default=options.get(OPT_SCAN_EVERY, DEFAULT_SCAN_EVERY)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=1000)),
        })
        return self.async_show_form(step_id="polling", data_schema=schema)


class VMFConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _settings: dict[str, Any]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> VMFOptionsFlow:
        return VMFOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._settings_step("user", user_input, {})

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._settings_step("reconfigure", user_input, self._get_reconfigure_entry().data)

    async def _settings_step(
        self, step: str, user_input: dict[str, Any] | None, defaults: Mapping[str, Any]
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            slave = user_input["slave"]
            if (
                isinstance(slave, bool)
                or not isinstance(slave, (int, float))
                or not 1 <= slave <= 247
                or int(slave) != slave
            ):
                errors["slave"] = "invalid_slave"
            else:
                try:
                    for key, maximum in (("fans", 64), ("outdoors", 4), ("mzc", 30)):
                        parse_units(user_input.get(key, ""), maximum)
                except ValueError:
                    errors["base"] = "invalid_units"
                else:
                    self._settings = {**user_input, "slave": int(slave)}
                    return await self._connection_step(f"{step}_connection", None)
        return self.async_show_form(step_id=step, data_schema=settings(user_input or defaults), errors=errors)

    async def async_step_user_connection(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._connection_step("user_connection", user_input)

    async def async_step_reconfigure_connection(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._connection_step("reconfigure_connection", user_input)

    async def _connection_step(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        reconfigure = step.startswith("reconfigure")
        entry = self._get_reconfigure_entry() if reconfigure else None
        if user_input is not None:
            data = {**self._settings, **user_input}
            unique_id = identity(data)
            if entry is not None:
                if any(other.entry_id != entry.entry_id and other.unique_id == unique_id for other in self._async_current_entries()):
                    return self.async_abort(reason="already_configured")
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
            if error := await async_test_connection(data):
                return self.async_show_form(
                    step_id=step, errors={"base": error},
                    data_schema=connection(self._settings["transport"], user_input),
                )
            if entry is not None:
                return self.async_update_reload_and_abort(entry, data=data, unique_id=unique_id, title=data["name"])
            return self.async_create_entry(title=data["name"], data=data)
        defaults = entry.data if entry and entry.data["transport"] == self._settings["transport"] else {}
        return self.async_show_form(step_id=step, data_schema=connection(self._settings["transport"], defaults))
