"""Private staging listener for an invitation-only workspace behind a TLS tunnel."""

import hashlib
import os
import re
import socket
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from dip.config import managed_store
from dip.gateway import receiver_trust
from dip.origin import WORKSPACE_HOST, public_host


def check_store_assignment(private: str, demo: str, configured: str) -> None:
    """Compare independently reviewed project references before connecting."""
    if (
        not all(
            isinstance(v, str) and re.fullmatch("[a-z0-9]{20}", v)
            for v in (private, demo)
        )
        or private == demo
        or private != configured
    ):
        raise ValueError("Private store assignment mismatch")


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
    host = public_host(env["DIP_WORKSPACE_HOST"])
    if host != WORKSPACE_HOST and any(
        k in env
        for k in (
            "DIP_PRIVATE_STORE_REF",
            "DIP_DEMO_STORE_REF",
            "DIP_APPROVED_SETUP_SHA256",
        )
    ):
        raise ValueError("Private assignments require the approved Workspace host")
    if host == WORKSPACE_HOST:
        check_store_assignment(
            env.get("DIP_PRIVATE_STORE_REF", ""),
            env.get("DIP_DEMO_STORE_REF", ""),
            env.get("DIP_SUPABASE_REF", ""),
        )
    return (
        host,
        managed_store("workspace"),
        receiver_trust(env["DIP_RECEIVER_CA_PEM"]),
    )


def release_content(folder: Path) -> tuple[str, bytes]:
    path = folder / "DIP-Setup.exe"
    if (
        path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size <= 64 * 1024 * 1024
    ):
        raise ValueError("Invalid installer")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    return digest, data


def release_message(host: str, digest: str) -> bytes:
    return f"DIP-Setup-v1\n{public_host(host)}\n{digest}\n".encode("ascii")


def installer(host: str, folder=Path("/run/dip-release")) -> tuple[str, bytes] | None:
    """Verify once and serve exactly the verified bytes from a read-only release mount."""
    key = os.environ.get("DIP_SETUP_PUBLIC_KEY")
    if key is None:
        return None
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid installer verification key")
    digest, data = release_content(folder)
    message = release_message(host, digest)
    signature = folder / "DIP-Setup.sig"
    if (
        signature.is_symlink()
        or not signature.is_file()
        or signature.stat().st_size != 64
    ):
        raise ValueError("Invalid signature file")
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
        signature.read_bytes(), message
    )
    return digest, data


def create_app():
    from dip.tenants import workspace_app

    host, url, trust = validate()
    release = installer(host)
    if host == WORKSPACE_HOST and (release[0] if release else None) != os.getenv(
        "DIP_APPROVED_SETUP_SHA256"
    ):
        raise ValueError("Private release assignment mismatch")
    app = workspace_app(invited=True, host=host, url=url, trust=trust)
    app.state.installer = release
    return app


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
