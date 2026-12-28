import httpx
import asyncio
from server import build

async def test():
    cfg = dict(listen="192.168.1.20", port=8766, mode="mock", outputs=[],
               allow=["192.168.1.0/24", "10.1.1.2/32"])
    try:
        build(cfg, "")
    except ValueError:
        pass
    else:
        raise AssertionError("LAN without token")
    token = "a"*40
    app,_ = build(cfg,token)
    for addr,secret,code in [
        ("192.168.2.1",token,403), ("10.1.1.3",token,403),
        ("192.168.1.3","",401), ("10.1.1.2","bad",401),
        ("192.168.1.3",token,404), ("10.1.1.2",token,404)]:
        transport = httpx.ASGITransport(app=app,client=(addr,1234))
        async with httpx.AsyncClient(transport=transport,trust_env=False) as client:
            response = await client.get("http://192.168.1.20:8766/probe",
                headers={"Authorization":"Bearer "+secret,"X-Forwarded-For":"10.1.1.2"})
            assert response.status_code == code, response
    print("ACL PASS")

asyncio.run(test())
