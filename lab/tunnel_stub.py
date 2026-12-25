#!/app/.venv/bin/python
"""Stand-in for cloudflared in the ingress lab. Same argv, environment and UID.

Listens on the lab network and pipes bytes to the loopback gateway, which is
what the real connector does after Cloudflare authenticates the tunnel.
"""

import asyncio
import os
import sys
from pathlib import Path


async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def carry(reader, writer):
    origin = await asyncio.open_connection("127.0.0.1", 8080)
    await asyncio.gather(pipe(reader, origin[1]), pipe(origin[0], writer))


async def ready(reader, writer):
    await reader.readline()
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    writer.close()


async def main():
    assert sys.argv[1] == "tunnel" and sys.argv[-1] == "run"
    assert os.environ["TUNNEL_TOKEN"] and os.environ["TUNNEL_TOKEN"] not in sys.argv
    assert not [k for k in os.environ if k.startswith(("DIP_", "RAILWAY_"))]
    try:
        Path(f"/proc/{os.getppid()}/environ").read_bytes()
    except PermissionError:
        print("Parent environment is unreadable", flush=True)
    else:
        raise SystemExit("The tunnel can read the gateway keys")
    await asyncio.start_server(ready, "127.0.0.1", 20241)
    await asyncio.start_server(carry, "0.0.0.0", 7000)
    await asyncio.Event().wait()


asyncio.run(main())
