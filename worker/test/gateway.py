"""Real ingress gateway on loopback with an in-memory receiver. Tests only."""

import asyncio
import json
import os
import signal
import ssl
import sys

import uvicorn

from dip import gateway
from dip.ingress import Signed
from dip.signing import keyring

seen, revoked = set(), []


def receiver(path, body, auth, trust):
    if revoked:
        return 401
    event = json.loads(body)["event_id"]
    if event in seen:
        return 200
    seen.add(event)
    return 201


async def main():
    gateway.forward = receiver
    boundary = Signed(os.environ["HOST"], keyring(os.environ["KEYS"].split(",")))
    if "--warm" in sys.argv:
        boundary.boot -= 60
    app = gateway.build(
        os.environ["DIGEST"],
        ssl.create_default_context(),
        boundary,
        measured="--measured" in sys.argv,
    )
    signal.signal(signal.SIGUSR1, lambda *_: revoked.append(1))
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=int(os.environ["PORT"]),
            proxy_headers=False,
            access_log=False,
            lifespan="off",
        )
    )
    await server.serve()


asyncio.run(main())
