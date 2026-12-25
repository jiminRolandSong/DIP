"""Private TLS listener for the dedicated staging receiver image."""

import os
import socket
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from dip.origin import destination
from dip.receiver import create_app


def validate() -> int:
    env = os.environ
    port = int(env["PORT"])
    host = env["RAILWAY_PRIVATE_DOMAIN"]
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-receiver"
        or not host.endswith(".railway.internal")
        or not 1024 <= port <= 65535
        or destination(env["DIP_RECEIVER_ORIGIN"]) != (host, port)
        or env.get("DIP_STORE_PROFILE") not in ("supabase-session", "supabase-direct")
        or any(
            env.get(key)
            for key in (
                "RAILWAY_PUBLIC_DOMAIN",
                "RAILWAY_TCP_PROXY_DOMAIN",
                "RAILWAY_TOKEN",
                "RAILWAY_API_TOKEN",
                "DIP_DASHBOARD_SHA256",
                "SUPABASE_SERVICE_ROLE_KEY",
            )
        )
    ):
        raise ValueError("Expected a private staging receiver")
    return port


def main() -> None:
    port = validate()
    with TemporaryDirectory() as tmp:
        cert = Path(tmp, "server.crt")
        key = Path(tmp, "server.key")
        cert.write_text(os.environ.pop("DIP_RECEIVER_CERT_PEM"))
        key.write_text(os.environ.pop("DIP_RECEIVER_KEY_PEM"))
        key.chmod(0o600)
        config = uvicorn.Config(
            create_app(),
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            ssl_version=ssl.PROTOCOL_TLS_SERVER,
            proxy_headers=False,
            access_log=False,
            server_header=False,
            timeout_keep_alive=5,
            limit_concurrency=64,
            ws="none",
        )
        with socket.create_server(
            ("", port), family=socket.AF_INET6, dualstack_ipv6=True
        ) as listener:
            server = uvicorn.Server(config)
            server.run(sockets=[listener])
            if not server.started:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
