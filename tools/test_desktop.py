"""Integration test for a fresh isolated USB Power mock desktop on Windows."""
import asyncio
import httpx
import subprocess
import sys
import os
import tempfile
import time
from pathlib import Path

import pywin32_bootstrap
import win32gui as gui
import win32process
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

exe = Path(sys.argv[1]).resolve()
title = "USB Power MCP v1.1.1"
if gui.FindWindow(None,title):
    raise RuntimeError("Exit the existing desktop before testing")
profile = tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"] = profile.name
proc = subprocess.Popen([str(exe)])
pid = proc.pid
for _ in range(100):
    hwnd = gui.FindWindow(None,title)
    if hwnd and gui.IsWindowVisible(hwnd):
        break
    time.sleep(.1)
time.sleep(.4)
assert hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == pid
buttons = {}
def collect(w, _):
    if gui.GetClassName(w) == "Button":
        buttons[gui.GetWindowText(w)] = w

gui.EnumChildWindows(hwnd, collect, None)
def click(label):
    gui.SendMessage(buttons[label], 0xF5, 0, 0)
    time.sleep(.6)

def reopen():
    subprocess.run([str(exe)],check=True, timeout=6)
    time.sleep(.55)
    assert gui.IsWindowVisible(hwnd) and not gui.IsIconic(hwnd)
    assert win32process.GetWindowThreadProcessId(hwnd)[1] == pid
    print("Restored",pid,hwnd,flush=True)

async def check():
    gui.ShowWindow(hwnd, 6)
    assert gui.IsIconic(hwnd)
    reopen()
    click("保存并启动")
    async with streamable_http_client("http://127.0.0.1:8766/mcp") as (r,w,_):
        async with ClientSession(r,w) as c:
            await c.initialize()
            async def status():
                data = (await c.call_tool("usb_status",{})).structuredContent
                assert data["mode"] == "mock"
                return data["levels"]["POWER"]
            assert await status() == 0
            async with httpx.AsyncClient(base_url="http://127.0.0.1:8766",trust_env=False) as rest:
                assert (await rest.post("/api/power/on")).json()["state"] == 1
                assert await status() == 1
                await c.call_tool("power_switch",{"action":"off"})
                assert (await rest.get("/api/status")).json()["levels"]["POWER"] == 0
            await c.call_tool("power_switch",{"action":"on"})
            for action in ("close","tray"):
                if action=="close":
                    gui.SendMessage(hwnd,0x10,0,0)
                else:
                    click("最小化到托盘")
                assert not gui.IsWindowVisible(hwnd)
                assert await status() == 1
                reopen()
                assert await status() == 1
            reopen()
    click("停止服务")
    assert gui.IsWindowVisible(hwnd)
    click("退出")
    assert not gui.IsWindow(hwnd)
    print("PASS")

try:
    asyncio.run(check())
    assert proc.wait(5)==0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait()
    profile.cleanup()
