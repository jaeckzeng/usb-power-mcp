"""Install project templates without replacing existing entries. Python 3.11+."""
import argparse
import getpass
import sys
import ipaddress
import json
import re
from pathlib import Path
import tempfile
import tomllib

BASE = Path(__file__).resolve().parent


def install(root, client, host, port, token, dry_run):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Select an existing project directory")
    addr = ipaddress.IPv4Address(host)
    if str(addr) == "255.255.255.255" or addr.is_unspecified or addr.is_multicast or not 1 <= port <= 65535:
        raise ValueError("Use a concrete IPv4 address and port 1..65535")
    profile = "lan" if not addr.is_loopback else "local"
    url = f"http://{addr}:{port}/mcp"
    token = token.strip()
    if token and (not token.isascii() or not token.isprintable() or " " in token
                  or token == "TOKEN_VALUE"):
        raise ValueError("Invalid USB Power token")
    plan = []
    def destination(rel):
        path = root / rel
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Unsafe destination: {path}")
        return path


    def add(rel, data, merge=False):
        path = destination(rel)
        if path.exists() and not merge:
            print("Keep existing:", path)
            return
        if path.exists() and path.read_bytes() == data:
            return
        plan.append((path, data))

    if token:
        bridge = destination(f".{client}/usb_power_stdio.py")
        source = (BASE / "usb_power_stdio.py").read_bytes()
        if bridge.exists() and bridge.read_bytes() != source:
            raise ValueError("Different bridge already exists: " + str(bridge))
        add(bridge.relative_to(root), source)

    def template(folder, ext):
        if token:
            name = "config.token.toml" if folder == "codex" else "mcp.token.json"
            data = (BASE / folder / name).read_text("utf-8")
            replacements = {"python3":sys.executable, "BRIDGE_PATH":str(bridge),
                            "http://WINDOWS_IP:8766/mcp":url, "TOKEN_VALUE":token}
            return re.sub(r'"(python3|BRIDGE_PATH|http://WINDOWS_IP:8766/mcp|TOKEN_VALUE)"',
                          lambda m: json.dumps(replacements[m[1]],ensure_ascii=False), data)

        prefix = "config" if folder == "codex" else "mcp"
        suffix = ".lan" if profile == "lan" else ""
        data = (BASE / folder / f"{prefix}{suffix}.{ext}").read_text("utf-8")
        origin = "127.0.0.1" if profile == "local" else "WINDOWS_IP"
        return data.replace(f"http://{origin}:8766/mcp", url)

    if client == "codex":
        rel = ".codex/config.toml"
        path = destination(rel)
        old = path.read_bytes() if path.is_file() else b""
        cfg = tomllib.loads(old.decode("utf-8-sig"))
        snippet = template("codex", "toml")
        current = cfg.get("mcp_servers", {}).get("usb-power")
        guidance, server = snippet.split("\n\n", 1)
        data = old.decode("utf-8-sig")
        if current is None:
            data = data + ("\n\n" if data else "") + server
        elif current != tomllib.loads(server)["mcp_servers"]["usb-power"]:
            raise ValueError("Existing usb-power differs in " + rel + ". Merge it manually.")
        if "developer_instructions" not in cfg:
            data = guidance + "\n\n" + data
        elif ".agents/skills/usb-power/SKILL.md" not in str(cfg["developer_instructions"]):
            print("Keep existing developer_instructions. Add this reference manually:", guidance)
        tomllib.loads(data)
        if data != old.decode("utf-8-sig"):
            add(rel, data.encode(), True)
    if client == "cursor":
        rel = ".cursor/mcp.json"
        path = destination(rel)
        cfg = json.loads(path.read_text("utf-8-sig")) if path.is_file() else {}
        servers = cfg.setdefault("mcpServers", {})
        entry = json.loads(template("cursor", "json"))["mcpServers"]["usb-power"]
        if "usb-power" not in servers:
            servers["usb-power"] = entry
            add(rel, (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode(), True)
        elif servers["usb-power"] != entry:
            raise ValueError("Existing usb-power differs in " + rel + ". Merge it manually.")
    files = ["skills/usb-power/SKILL.md","USB-POWER.md"]
    if client == "cursor":
        files.append("rules/usb-power.mdc")
    for name in files:
        prefix = ".agents" if client == "codex" and name.startswith("skills/") else "." + client
        add(f"{prefix}/{name}", (BASE/client/name).read_bytes())
    for path, data in plan:
        print("Merge:" if path.exists() else "Create:", path)
        if dry_run:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            folder = Path.home() / ".usb-power-mcp" / "backups"
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder, prefix=path.name+"-", delete=False) as f:
                f.write(path.read_bytes())
                print("Local backup:", f.name)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
        tmp.replace(path)
    print("Dry run" if dry_run else "Done", url, profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--client", choices=["codex","cursor"], required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--token", action="store_true", help="Prompt privately for a token stored in project MCP env")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        token = getpass.getpass("USB Power token (blank for none): ") if args.token else ""
        install(args.project,args.client,args.host,args.port,token,args.dry_run)
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
