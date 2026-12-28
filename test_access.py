import asyncio
import tempfile
from pathlib import Path
import httpx
from server import build, addresses, networks
from token_store import TokenStore


async def check():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"token.dpapi"
        store = TokenStore(path)
        assert not store.load()
        token = store.generate()
        assert token.encode() not in path.read_bytes()
        assert TokenStore(path).load() == token
        assert store.generate() != token

    cfg = dict(listen="10.0.0.93", port=8766, mode="mock", outputs=["POWER"],
               allow="10.0.0.1，10.0.0.2; 192.168.3.0/24,127.0.0.1")
    assert addresses(cfg) == ["10.0.0.93","127.0.0.1"]
    for bad in ("","0.0.0.0/0","10.0.0.1,broken","0.0.0.0/1,128.0.0.0/1"):
        try:
            networks(bad)
        except ValueError:
            continue
        raise AssertionError(bad)

    for host in ("0.0.0.0","224.0.0.1","255.255.255.255"):
        try:
            build(dict(cfg,listen=host,token_enabled=False),"")
        except ValueError:
            continue
        raise AssertionError(host)

    for enabled in (True,False,True):
        app,ctrl = build(dict(cfg,token_enabled=enabled),token)
        for peer in ("10.0.0.1","10.0.0.2","192.168.3.4","127.0.0.1","10.0.0.3"):
            host = "127.0.0.1" if peer.startswith("127.") else cfg["listen"]
            transport = httpx.ASGITransport(app=app,client=(peer,1234))
            async with httpx.AsyncClient(transport=transport,base_url=f"http://{host}:8766") as c:
                c.headers["X-Forwarded-For"]="10.0.0.1"
                if peer == "10.0.0.3":
                    for url in ("/api/status","/mcp"):
                        assert (await c.get(url,headers={"Authorization":"Bearer "+token})).status_code==403
                    continue
                if enabled:
                    for url in ("/api/status","/mcp"):
                        assert (await c.get(url)).status_code==401
                        assert (await c.get(url,headers={"Authorization":"Bearer bad"})).status_code==401
                    c.headers["Authorization"]="Bearer "+token
                assert (await c.get("/api/health")).json()["ok"]
                assert (await c.post("/api/power/on",headers={"Origin":"http://other"})).status_code==403
                assert (await c.post("/api/power/off")).json()["state"]==0
                assert (await c.post("/api/power/on")).json()["state"]==1
                assert (await c.post("/api/power/cycle",json={"delay_ms":100})).json()["state"]==1
                assert (await c.get("/api/status")).json()["levels"]=={"POWER":1,"DATA":0}
                assert (await c.post("/api/data/on")).status_code==403
                assert (await c.post("/api/serial",json={"hex_frame":"A00203A5"})).status_code==403
                assert (await c.post("/api/serial",json={"hex_frame":"A00205A7"})).json()["state"]==0
        ctrl.close()
    print("REST, multiple IPs, token persistence and permissions PASS")


asyncio.run(check())
