"""Read-only MCP smoke check against the running local service."""
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def check():
    async with streamable_http_client("http://127.0.0.1:8766/mcp") as (r,w,_):
        async with ClientSession(r,w) as client:
            await client.initialize()
            names = {t.name for t in (await client.list_tools()).tools}
            print(names)
            assert names == {"usb_status","power_switch","data_switch","serial_command","usb_write"}
            for name,args in [
                ("usb_status",{}),
                ("power_switch",{"action":"query"}),
                ("data_switch",{"action":"query"}),
                ("serial_command",{"hex_frame":"A0 02 05 A7"}),
            ]:
                response = await client.call_tool(name,args)
                assert not response.isError, response.content
                print(name,response.structuredContent)


if __name__ == "__main__":
    asyncio.run(check())
