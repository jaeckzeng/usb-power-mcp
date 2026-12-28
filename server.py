import hmac
import ipaddress as ip
import json
import os
from pathlib import Path
from devices import check_device
from control import Controller, PINS, validate_aliases
from typing import Any, Literal

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import PlainTextResponse

def open_device(cfg):
    import serial
    from serial.tools.list_ports import comports
    check_device(comports(), cfg["com"], cfg.get("serial"))
    return serial.Serial(cfg["com"], cfg.get("baudrate",9600), timeout=.5, write_timeout=.5)


def build(cfg, token):
    host = ip.IPv4Address(cfg["listen"])
    port = cfg["port"]
    if host.is_unspecified or host.is_multicast or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Specify one local interface IPv4 address and valid port")
    nets = [ip.IPv4Network(x) for x in cfg["allow"]]
    if not nets or any(net.prefixlen == 0 for net in nets):
        raise ValueError("Specify allowed IPv4 networks, /0 disabled")
    if not host.is_loopback and len(token) < 32:
        raise ValueError("Set USB_POWER_MCP_TOKEN (at least 32 characters) for LAN")
    expected = ("Bearer " + token).encode("ascii")
    authority = f"{host}:{port}"
    mcp = FastMCP("usb-power", stateless_http=True, json_response=True,
                  transport_security=TransportSecuritySettings(
                      enable_dns_rebinding_protection=True, allowed_hosts=[authority],
                      allowed_origins=["http://" + authority]))
    outputs = cfg["outputs"]
    if not isinstance(outputs, list) or len(set(outputs)) != len(outputs):
        raise ValueError("Invalid outputs")
    if set(outputs) - set(PINS): raise ValueError("Unknown channel")
    mode = cfg["mode"]
    if mode not in ("mock", "serial"):
        raise ValueError("Unknown mode")
    device = None

    aliases = validate_aliases(cfg.get("aliases", {}))
    mapping = ", ".join(
        pin + (f" ({aliases[pin]})" if pin in aliases else "")
        + (" output" if pin in outputs else " input") for pin in PINS
    )

    @mcp.tool(description="Query both switches (0 off, 1 on), aliases and writable channels. " + mapping)
    def usb_status() -> dict[str, Any]:
        return controller.read()

    actions = ("off","on","toggle","query")

    @mcp.tool(description="CH1 USB 5V power only. Query leaves power unchanged.")
    def power_switch(action: Literal["off","on","toggle","query"]) -> dict[str, Any]:
        return controller.write("POWER", actions.index(action))

    @mcp.tool(description="CH2 USB D+ and D- together. Query leaves data unchanged.")
    def data_switch(action: Literal["off","on","toggle","query"]) -> dict[str, Any]:
        return controller.write("DATA", actions.index(action))

    @mcp.tool(description="One USB switch HEX frame: A0 channel opcode checksum (sum). "
              "01 power, 02 data. Opcodes 00/01 off/on without reply, 02/03 off/on with reply, "
              "04 toggle, 05 query. Example A0 01 05 A6. Respects read-only channels.")
    def serial_command(hex_frame: str) -> dict[str, Any]:
        return controller.command(hex_frame)

    @mcp.tool(description="Set a writable POWER/DATA channel or its alias. " + mapping)
    def usb_write(channel: str, level: Literal[0,1]) -> dict[str, Any]:
        return controller.write(channel,level)

    inner = mcp.streamable_http_app()

    async def app(scope, receive, send):
        if scope["type"] == "http":
            try:
                peer = ip.IPv4Address(scope["client"][0])
                allowed = any(peer in net for net in nets)
            except (KeyError, TypeError, ValueError, IndexError):
                allowed = False
            headers = scope["headers"]
            auth = [v for k,v in headers if k == b"authorization"]
            if not allowed:
                return await PlainTextResponse("Forbidden", 403)(scope, receive, send)
            if token and (len(auth) != 1 or not hmac.compare_digest(auth[0], expected)):
                return await PlainTextResponse("Unauthorized", 401,
                    headers={"WWW-Authenticate":"Bearer"})(scope, receive, send)
        await inner(scope, receive, send)

    if mode == "serial":
        device = open_device(cfg)
    controller = Controller(mode, outputs, device, aliases)
    return app, controller


if __name__ == "__main__":
    config = json.loads(Path(__file__).with_name("config.json").read_text("utf-8-sig"))
    application, hardware = build(config, os.getenv("USB_POWER_MCP_TOKEN", ""))
    try:
        print("Mode:", config["mode"], "Outputs:", config["outputs"], flush=True)
        uvicorn.run(application, host=config["listen"], port=config["port"],
                    proxy_headers=False, ws="none", access_log=False)
    finally:
        if hardware:
            hardware.close()
