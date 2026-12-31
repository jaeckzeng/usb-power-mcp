import hmac
import socket
import re
from contextlib import ExitStack, contextmanager
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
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


def networks(values):
    if isinstance(values, str):
        values = re.split(r"[,，;；\s]+", values.strip())
    if not isinstance(values, list) or not values or not all(isinstance(x,str) for x in values):
        raise ValueError("Specify allowed IPv4 addresses or networks")
    nets = list(dict.fromkeys(ip.IPv4Network(x.strip()) for x in values))
    if any(n.prefixlen == 0 for n in ip.collapse_addresses(nets)):
        raise ValueError("Allowing all IPv4 addresses is disabled")
    return nets


def addresses(cfg):
    host = ip.IPv4Address(cfg["listen"])
    if host.is_unspecified or host.is_multicast or host == ip.IPv4Address("255.255.255.255"):
        raise ValueError("Specify a local IPv4 address")
    result = [str(host)]
    if not host.is_loopback and any(ip.IPv4Address("127.0.0.1") in n for n in networks(cfg["allow"])):
        result.append("127.0.0.1")
    return result


@contextmanager
def listeners(cfg):
    with ExitStack() as stack:
        sockets = []
        for addr in addresses(cfg):
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((addr, cfg["port"]))
            sockets.append(sock)
        yield sockets


async def rest(request, ctrl):
    path = request.url.path
    if path in ("/api/status", "/api/health"):
        if request.method != "GET":
            return JSONResponse({"error":"GET required"},405)
        if path == "/api/health":
            return JSONResponse({"mode":ctrl.mode,"ok":not ctrl.error},503 if ctrl.error else 200)
        return JSONResponse(await run_in_threadpool(ctrl.read,"REST"))
    match = re.fullmatch(r"/api/(power|data)/(on|off|toggle|query)",path)
    if not match and path not in ("/api/power/cycle","/api/serial"):
        return JSONResponse({"error":"Unknown endpoint"},404)
    if request.method != "POST":
        return JSONResponse({"error":"POST required"},405)
    if match:
        channel, action = match.groups()
        index = ("off","on","toggle","query").index(action)
        result = await run_in_threadpool(ctrl.write,channel,index,"REST")
    else:
        payload = await request.body()
        body = json.loads(payload) if payload else {}
        if not isinstance(body,dict):
            raise ValueError("Expected JSON object")
        if path == "/api/serial":
            if not isinstance(body.get("hex_frame"),str):
                raise ValueError("Expected hex_frame")
            result = await run_in_threadpool(ctrl.command,body["hex_frame"],"REST")
        else:
            if set(body) - {"delay_ms"}:
                raise ValueError("Expected delay_ms")
            result = await run_in_threadpool(ctrl.cycle,body.get("delay_ms",3000))
    return JSONResponse(result)


def build(cfg, token):
    host = ip.IPv4Address(cfg["listen"])
    port = cfg["port"]
    if host.is_unspecified or host.is_multicast or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Specify one local interface IPv4 address and valid port")
    nets = networks(cfg["allow"])
    enabled = cfg.get("token_enabled", bool(token) or not host.is_loopback)
    if type(enabled) is not bool:
        raise ValueError("token_enabled must be true or false")
    if enabled and (len(token)<32 or not token.isascii() or not token.isprintable() or " " in token):
        raise ValueError("Set USB_POWER_MCP_TOKEN (32+ non-space ASCII characters)")
    expected = ("Bearer " + token).encode("ascii") if enabled else None
    authorities = [f"{addr}:{port}" for addr in addresses(cfg)]
    origins = ["http://" + addr for addr in authorities]
    mcp = FastMCP("usb-power", stateless_http=True, json_response=True,
                  transport_security=TransportSecuritySettings(
                      enable_dns_rebinding_protection=True, allowed_hosts=authorities,
                      allowed_origins=origins))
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
            if enabled and (len(auth) != 1 or not hmac.compare_digest(auth[0], expected)):
                return await PlainTextResponse("Unauthorized", 401,
                    headers={"WWW-Authenticate":"Bearer"})(scope, receive, send)
            if scope["path"].startswith("/api/"):
                req = Request(scope, receive)
                if (req.headers.getlist("host") not in [[a] for a in authorities]
                        or any(o not in origins for o in req.headers.getlist("origin"))
                        or req.headers.get("sec-fetch-site") == "cross-site"):
                    return await PlainTextResponse("Forbidden",403)(scope,receive,send)
                try:
                    response = await rest(req, controller)
                except PermissionError as exc:
                    response = JSONResponse({"error":str(exc)},403)
                except ValueError as exc:
                    response = JSONResponse({"error":str(exc)},400)
                except (OSError,RuntimeError) as exc:
                    response = JSONResponse({"error":str(exc)},503)
                return await response(scope,receive,send)
        await inner(scope, receive, send)

    if mode == "serial":
        device = open_device(cfg)
    controller = Controller(mode, outputs, device, aliases,
                            reopen=(lambda: open_device(cfg)) if mode == "serial" else None)
    return app, controller


if __name__ == "__main__":
    config = json.loads(Path(__file__).with_name("config.json").read_text("utf-8-sig"))
    application, hardware = build(config, os.getenv("USB_POWER_MCP_TOKEN", ""))
    try:
        print("Mode:", config["mode"], "Outputs:", config["outputs"], flush=True)
        with listeners(config) as sockets:
            if hardware.reopen:
                hardware.monitor.start()
            uvicorn.Server(uvicorn.Config(application,proxy_headers=False,ws="none",
                                          access_log=False)).run(sockets=sockets)
    finally:
        if hardware:
            hardware.close()
