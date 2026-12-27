"""Private staging listener for an invitation-only workspace behind a TLS tunnel."""

import os
import re
import socket
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from dip.config import managed_store
from dip.gateway import receiver_trust
from dip.origin import hostname


def public_host(value: str) -> str:
    host = hostname(value)
    if not re.fullmatch(r".+\.[a-z]{2,63}", host) or host.endswith(
        (".internal", ".localhost", ".local")
    ):
        raise ValueError("Expected a public DNS hostname")
    return host


def validate():
    env = os.environ
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-workspace"
        or env.get("RAILWAY_PRIVATE_DOMAIN") != "dip-workspace.railway.internal"
        or not 1024 <= int(env["PORT"]) <= 65535
        or any(
            k in env
            for k in (
                "DIP_PERSONAL",
                "RAILWAY_PUBLIC_DOMAIN",
                "RAILWAY_TCP_PROXY_DOMAIN",
                "RAILWAY_API_TOKEN",
                "RAILWAY_TOKEN",
                "DIP_DASHBOARD_SHA256",
                "SUPABASE_SERVICE_ROLE_KEY",
                "DIP_COPILOT",
                "DIP_CA_FILE",
            )
        )
        or any(k.startswith(("TARGET_", "PG", "OBSERVER_")) for k in env)
    ):
        raise ValueError("Expected an isolated private staging workspace")
    return (
        public_host(env["DIP_WORKSPACE_HOST"]),
        managed_store("workspace"),
        receiver_trust(env["DIP_RECEIVER_CA_PEM"]),
    )


def create_app():
    from dip.tenants import workspace_app

    host, url, trust = validate()
    return workspace_app(invited=True, host=host, url=url, trust=trust)


def main():
    with TemporaryDirectory() as tmp:
        cert = Path(tmp, "cert.pem")
        key = Path(tmp, "key.pem")
        key.write_text(os.environ.pop("DIP_WORKSPACE_KEY_PEM"))
        key.chmod(0o600)
        cert.write_text(os.environ.pop("DIP_WORKSPACE_CERT_PEM"))
        config = uvicorn.Config(
            create_app(),
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            ssl_version=ssl.PROTOCOL_TLS_SERVER,
            proxy_headers=False,
            access_log=False,
            server_header=False,
            limit_concurrency=48,
            ws="none",
            timeout_keep_alive=5,
        )
        with socket.create_server(
            ("", int(os.environ["PORT"])), family=socket.AF_INET6, dualstack_ipv6=True
        ) as listener:
            server = uvicorn.Server(config)
            server.run(sockets=[listener])
            if not server.started:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
