"""Exercise the client bridge against a loopback-only simulated server."""
import asyncio
import secrets
import socket
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from service import Service


async def check():
    host = "127.0.0.1"
    with socket.socket() as probe:
        probe.bind((host,0))
        port = probe.getsockname()[1]
    token = secrets.token_urlsafe(32)
    cfg = dict(listen=host, port=port, mode="mock", outputs=[], allow=[host], token_enabled=True)
    service = Service(cfg,token)
    service.start()
    try:
        deadline = time.monotonic()+8
        while not (service.http and service.http.started):
            assert service.is_alive() and time.monotonic()<deadline, service.error
            await asyncio.sleep(.1)
        root = Path(__file__).resolve().parent
        if root.name == "runtime":
            root = root.parent
        bridge = root / "docs/clients/usb_power_stdio.py"
        params = StdioServerParameters(command=sys.executable,
            args=["-I",str(bridge),f"http://{host}:{port}/mcp"],
            env={"USB_POWER_MCP_TOKEN":token})
        async with stdio_client(params) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                assert any(t.name=="usb_status" for t in (await session.list_tools()).tools)
                result = await session.call_tool("usb_status",{})
                assert result.structuredContent["mode"]=="mock"
                print("Authenticated stdio to HTTP PASS")
    finally:
        service.stop()
        service.join(8)


asyncio.run(check())
