"""Local serial-number exclusions shared by desktop, diagnostics and CLI."""
import json
import os
from pathlib import Path

def exclusion_file():
    return Path(os.environ["LOCALAPPDATA"]) / "USB-Power-MCP" / "excluded.json"

def exclusions():
    try:
        values = json.loads(exclusion_file().read_text("utf-8"))
    except FileNotFoundError:
        return set()
    if not isinstance(values, list) or not all(isinstance(x,str) and x.strip() for x in values):
        raise ValueError("排除列表格式错误，暂停硬件访问")
    return {s.upper() for s in values}

def save_exclusions(values):
    path = exclusion_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(sorted(set(s.upper() for s in values)), indent=2), "utf-8")
    tmp.replace(path)

def check_allowed(serial):
    if serial.upper() in exclusions():
        raise ValueError("此序列号已排除，禁止启动和检测。")


def identity(port):
    return port.serial_number or port.device

class DeviceMissing(ValueError):
    """The selected COM port no longer identifies the selected CH340."""


def check_device(ports, com, serial):
    matches = [p for p in ports if p.device == com and (p.vid,p.pid) == (0x1A86,0x7523)]
    if len(matches) != 1 or (serial and identity(matches[0]) != serial):
        raise DeviceMissing("CH340 device missing or changed")
    check_allowed(identity(matches[0]))
