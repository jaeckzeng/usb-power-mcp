"""Exercise the same installer used by the portable ZIP."""
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib

script = Path(__file__).with_name("install.py")
with TemporaryDirectory() as folder:
    home = Path(folder)
    def run(client, project, *extra, fail=False):
        env = dict(os.environ, HOME=folder, USERPROFILE=folder)
        result = subprocess.run([sys.executable, str(script), "--client", client,
            "--project", str(project), *extra], env=env, capture_output=True, input=b"")
        assert (result.returncode != 0) == fail, result.stderr

    for client in ["cursor","codex"]:
        target = home / (client + " sample")
        target.mkdir()
        run(client,target,"--dry-run")
        assert not list(target.iterdir())
        run(client,target)
        base = target/("."+client)
        skill_root = target/".agents" if client=="codex" else base
        assert set(target.iterdir()) == {base,skill_root}
        if client=="cursor":
            assert (base/"rules/usb-power.mdc").is_file()
        assert (skill_root/"skills/usb-power/SKILL.md").is_file()
        assert (base/"USB-POWER.md").is_file()
        skill = (skill_root/"skills/usb-power/SKILL.md").read_text("utf8")
        assert skill.startswith("---\nname: usb-power\ndescription: ")
        assert f".{client}/USB-POWER.md" in skill and "usb_status" in skill
        if client=="cursor":
            rule = (base/"rules/usb-power.mdc").read_text("utf8")
            assert ".cursor/skills/usb-power/SKILL.md" in rule
        file = base/("config.toml" if client=="codex" else "mcp.json")
        old = file.read_bytes()
        assert b"http://127.0.0.1:8766/mcp" in old
        assert b"USB_POWER_MCP_TOKEN" not in old
        if client=="codex":
            assert ".agents/skills/" in tomllib.loads(old.decode())["developer_instructions"]
        (base/"USB-POWER.md").write_text("custom")
        run(client,target)
        run(client,target,"--host","192.168.2.3",fail=True)
        assert file.read_bytes()==old and (base/"USB-POWER.md").read_text()=="custom"
        if client=="codex":
            file.write_text('developer_instructions="keep"\n[mcp_servers.other]\nurl="http://localhost:2222"')
        else:
            file.write_text('{"mcpServers":{"other":{"url":"http://localhost:2222"}}}')
        run(client,target,"--host","192.168.2.3","--port","8800")
        content=file.read_text()
        assert "USB_POWER_MCP_TOKEN" not in content and "http://192.168.2.3:8800/mcp" in content
        if client=="codex":
            assert tomllib.loads(content)["developer_instructions"]=="keep"
            servers=tomllib.loads(content)["mcp_servers"]
        else:
            servers=json.loads(content)["mcpServers"]
        assert set(servers)=={"other","usb-power"}
        secured = home/(client+" auth")
        secured.mkdir()
        install = runpy.run_path(str(script))["install"]
        secret = "test-only-" + "x"*32
        install(secured,client,"192.168.2.3",8766,secret,False)
        text = (secured/base.name/file.name).read_text()
        if client=="codex":
            server = tomllib.loads(text)["mcp_servers"]["usb-power"]
        else:
            server = json.loads(text)["mcpServers"]["usb-power"]
        assert server["env"] == {"USB_POWER_MCP_TOKEN":secret}
        assert server["args"][-1]=="http://192.168.2.3:8766/mcp"
        assert Path(server["args"][1]).read_bytes()==script.with_name("usb_power_stdio.py").read_bytes()
        assert "url" not in server and secret not in str(server["args"])
    assert len(list((home/".usb-power-mcp/backups").iterdir()))==2
print("Client templates PASS")
