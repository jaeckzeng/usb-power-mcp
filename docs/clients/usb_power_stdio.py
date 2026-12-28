"""Forward stdio MCP messages to USB Power's stateless JSON HTTP endpoint."""
import http.client
import ipaddress
import json
import os
import sys
from urllib.parse import urlsplit


def main():
    endpoint = urlsplit(sys.argv[1])
    host = ipaddress.IPv4Address(endpoint.hostname)
    if endpoint.scheme != "http" or endpoint.path != "/mcp" or not endpoint.port:
        raise SystemExit("Expected http://IPv4:port/mcp")
    token = os.environ.pop("USB_POWER_MCP_TOKEN", "").strip()
    if not token or token == "TOKEN_VALUE":
        raise SystemExit("Missing USB Power token in MCP config")
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "Authorization": "Bearer " + token}
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        message = json.loads(line)
        conn = http.client.HTTPConnection(str(host), endpoint.port, timeout=40)
        try:
            conn.request("POST", "/mcp", line, headers)
            response = conn.getresponse()
            data = response.read()
            if "id" not in message:
                continue
            if response.status != 200:
                raise ValueError("HTTP " + str(response.status))
            reply = json.loads(data)
            if not isinstance(reply, dict) or reply.get("id") != message["id"]:
                raise ValueError("Invalid USB Power reply")
        except (OSError, ValueError, http.client.HTTPException) as exc:
            if "id" not in message:
                continue
            reason = str(exc) if str(exc) in ("HTTP 401", "HTTP 403") else "USB Power request failed"
            reply = {"jsonrpc":"2.0", "id":message["id"],
                     "error":{"code":-32000, "message":reason}}
        finally:
            conn.close()
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
