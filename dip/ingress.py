"""Cloudflare ingress profile. Loopback gateway plus one supervised cloudflared.

Network position grants nothing here. Every request carries a Worker signature.
"""

import asyncio
import ctypes
import hashlib
import http.client
import ipaddress
import os
import re
import signal
import socket
from contextlib import contextmanager
from time import monotonic, time

import uvicorn
from starlette.requests import Request

from dip.gateway import Refused, address, build, isolated, receiver_trust
from dip.origin import hostname
from dip.signing import AHEAD, PAST, Claim, Nonces, keyring

PORT = 8080
METRICS = 20241
UPSTREAM = "gateway.dip.internal"  # Fixed Host sent by the Worker.
STARTUP = 60
CLOUDFLARED = (
    "/usr/local/bin/cloudflared",
    "tunnel",
    "--no-autoupdate",
    "--loglevel",
    "warn",  # Debug output would include request headers.
    "--metrics",
    f"127.0.0.1:{METRICS}",
    "--management-diagnostics=false",
    "--grace-period",
    "5s",
    "--protocol",
    "quic",  # Workers VPC does not support HTTP/2 tunnels.
    "run",
)


def network(value: str) -> str:
    """Quota subject. One IPv6 subscriber controls at least a /64."""
    ip = ipaddress.ip_address(address(value))
    return (
        str(ip)
        if ip.version == 4
        else str(ipaddress.ip_network((ip, 64), strict=False))
    )


class Signed:
    """Verify the Worker before quotas, body buffering or any upstream work."""

    def __init__(self, host: str, keys: dict[str, bytes]):
        self.host = host
        self.keys = keys
        self.nonces = Nonces()
        # The nonce memory died with the previous process. Refuse anything it
        # could have accepted, including a signature from a leading clock.
        self.boot = int(time()) + AHEAD

    def admit(self, request: Request) -> str:
        h = request.headers
        names = ("key", "timestamp", "nonce", "client", "body", "signature")
        values = [h.getlist("x-dip-" + name) for name in names]
        auth = h.getlist("authorization")
        if (
            not request.client
            or request.client.host != "127.0.0.1"
            or h.getlist("host") != [UPSTREAM]
            or any(len(value) != 1 for value in values)
            or len(auth) > 1
        ):
            raise Refused(403)
        name, timestamp, nonce, client, body, signature = (v[0] for v in values)
        if (
            not re.fullmatch("[1-9][0-9]{9}", timestamp)
            or not re.fullmatch("[A-Za-z0-9_-]{22}", nonce)
            or not re.fullmatch("[a-f0-9]{64}", body)
            or not re.fullmatch("[a-f0-9]{64}", signature)
        ):
            raise Refused(403)
        claim = Claim(
            key=name,
            timestamp=timestamp,
            nonce=nonce,
            host=self.host,
            method=request.method,
            path=request.scope["raw_path"].decode("latin-1"),
            client=client,
            body=body,
            authorization=auth[0] if auth else "",
        )
        if not claim.verify(self.keys, signature):
            raise Refused(403)
        sent, now = int(timestamp), time()
        if not now - PAST <= sent <= now + AHEAD or nonce in self.nonces:
            raise Refused(403)
        if sent <= self.boot:
            raise Refused(503)
        try:
            return network(client)
        except ValueError:
            raise Refused(403) from None

    def reserve(self, request: Request) -> None:
        # No await separates this from admit, so a nonce cannot be raced. Quotas
        # come first and bound the memory, so a full set is a fault, not load.
        if not self.nonces.add(request.headers["x-dip-nonce"], time()):
            raise Refused(503)

    def intact(self, request: Request, body: bytes) -> bool:
        return hashlib.sha256(body).hexdigest() == request.headers["x-dip-body"]


class Server(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        yield  # The supervisor stops the tunnel before the gateway.


def tunnel_ready() -> bool:
    conn = http.client.HTTPConnection("127.0.0.1", METRICS, timeout=2)
    try:
        conn.request("GET", "/ready")
        return conn.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


async def never_ready(deadline: float) -> None:
    """Return only if the tunnel misses its first connection."""
    end = monotonic() + deadline
    while monotonic() < end:
        if await asyncio.to_thread(tunnel_ready):
            print("Tunnel connected", flush=True)
            await asyncio.Event().wait()
        await asyncio.sleep(0.5)
    print("Tunnel did not connect. Check outbound UDP 7844 and the token", flush=True)


async def supervise(app, command, env, *, port, startup) -> int:
    """Run both processes or neither. Zero only after a requested stop."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    server = Server(
        uvicorn.Config(
            app,
            proxy_headers=False,
            access_log=False,
            server_header=False,
            ws="none",
            lifespan="off",
            limit_concurrency=64,
            # Loopback reconnects are free. Idle pools would eat the limit above.
            headers=[("Connection", "close")],
            timeout_graceful_shutdown=6,
        )
    )
    tunnel = None
    with socket.create_server(("127.0.0.1", port)) as listener:
        web = asyncio.create_task(server.serve(sockets=[listener]))
        watch = [web, asyncio.create_task(stop.wait())]
        try:
            while not server.started and not web.done() and not stop.is_set():
                await asyncio.sleep(0.05)
            if server.started and not stop.is_set():
                tunnel = await asyncio.create_subprocess_exec(
                    *command, env=env, stdin=asyncio.subprocess.DEVNULL
                )
                watch.append(asyncio.create_task(tunnel.wait()))
                watch.append(asyncio.create_task(never_ready(startup)))
            await asyncio.wait(watch, return_when=asyncio.FIRST_COMPLETED)
        finally:
            requested = stop.is_set()
            if tunnel and tunnel.returncode is None:
                tunnel.terminate()
                try:
                    await asyncio.wait_for(tunnel.wait(), 8)
                except TimeoutError:
                    tunnel.kill()
                    await tunnel.wait()
            server.should_exit = True
            await asyncio.wait([web], timeout=8)
            for task in watch:
                task.cancel()
    print("Stopped" if requested else "Ingress failed. Exiting", flush=True)
    return 0 if requested else 1


def configure(env):
    """Validate the isolated service. Return the app and the tunnel token."""
    host = hostname(env["DIP_PUBLIC_HOST"])
    token = env["TUNNEL_TOKEN"]
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-ingress"
        or not host.endswith(".workers.dev")
        or not re.fullmatch(r"[A-Za-z0-9+/_=-]{40,1024}", token)
        or not isolated(env)
        or any(
            k.startswith(("CLOUDFLARE_", "CF_"))
            or k in {"RAILWAY_PUBLIC_DOMAIN", "DIP_EDGE_PEERS"}
            for k in env
        )
    ):
        raise ValueError("Expected an isolated staging ingress without a public domain")
    keys = [env["DIP_INGRESS_KEY"]]
    if env.get("DIP_INGRESS_KEY_NEXT"):
        keys.append(env["DIP_INGRESS_KEY_NEXT"])
    trust = receiver_trust(env["DIP_RECEIVER_CA_PEM"])
    app = build(
        env["DIP_DEMO_SHA256"],
        trust,
        Signed(host, keyring(keys)),
        env.get("DIP_SCHEDULE", ""),
        measured=env.get("DIP_DEMO_METRICS") == "1",
    )
    return app, token


def main() -> None:
    # cloudflared shares this UID. Hide /proc/<pid>/environ, which holds the keys.
    if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "PR_SET_DUMPABLE")
    app, token = configure(os.environ)
    child = {
        "PATH": "/usr/bin:/bin",
        "HOME": "/tmp",
        "SSL_CERT_FILE": "/etc/ssl/certs/ca-certificates.crt",
        "TUNNEL_TOKEN": token,
    }
    raise SystemExit(
        asyncio.run(supervise(app, CLOUDFLARED, child, port=PORT, startup=STARTUP))
    )


if __name__ == "__main__":
    main()
