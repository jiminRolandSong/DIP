import os
import re
import ssl
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO

from sqlalchemy import URL


def _cloud() -> bool:
    return bool(os.getenv("DIP_CLOUD") or os.getenv("RAILWAY_ENVIRONMENT_ID"))


@lru_cache(maxsize=1)
def _bundle(pem: str) -> IO[str]:
    if "PRIVATE KEY" in pem or "-----BEGIN CERTIFICATE-----" not in pem:
        raise ValueError("Invalid DIP_CA_PEM")
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
    except (ValueError, ssl.SSLError):
        raise ValueError("Invalid DIP_CA_PEM") from None
    file = NamedTemporaryFile(mode="w", encoding="ascii")  # noqa: SIM115 - cached until process exit
    file.write(pem)
    file.flush()
    return file


def ca_file() -> str:
    pem = os.getenv("DIP_CA_PEM")
    if pem:
        if os.getenv("DIP_CA_FILE"):
            raise ValueError("Choose only one of DIP_CA_FILE and DIP_CA_PEM")
        return _bundle(pem).name
    return os.getenv("DIP_CA_FILE", "")


def validate_cloud(*roles: str) -> None:
    """Report configuration keys only, before starting any connections."""
    if not _cloud():
        return
    invalid = set()
    for role in roles:
        prefix = "TARGET" if role in {"observer", "workload"} else "STORE"
        password = f"{role.upper()}_PASSWORD"
        if not os.getenv(password, "").strip():
            invalid.add(password)
        host = os.getenv(f"{prefix}_HOST", "")
        if not host or any(c in host for c in ",/ ") or host.strip() != host:
            invalid.add(f"{prefix}_HOST")
        port = os.getenv(f"{prefix}_PORT", "5432")
        if not (
            port.isascii()
            and port.isdecimal()
            and len(port) <= 5
            and 1 <= int(port) <= 65535
        ):
            invalid.add(f"{prefix}_PORT")
    ca = Path(ca_file())
    if not ca.is_file() or not os.access(ca, os.R_OK):
        invalid.add("DIP_CA_FILE")
    if invalid:
        raise ValueError(
            "Missing or invalid cloud database settings: " + ", ".join(sorted(invalid))
        )


def database(role: str) -> URL:
    if "DIP_STORE_PROFILE" in os.environ:
        if role not in ("workspace", "receiver"):
            raise ValueError("Managed storage requires the isolated tenancy profile")
        return managed_store(role)
    validate_cloud(role)
    target = role in {"observer", "workload"}
    prefix = "TARGET" if target else "STORE"
    host = os.getenv(f"{prefix}_HOST", "target" if target else "store")
    password = os.getenv(f"{role.upper()}_PASSWORD")
    if password is None:
        password = Path("/run/secrets", role).read_text().strip()
    if not password or not host or "," in host or "/" in host:
        raise ValueError("invalid database configuration")
    query = {"connect_timeout": "2"}
    if _cloud():
        query.update(sslmode="verify-full", sslrootcert=ca_file())
    return URL.create(
        "postgresql+psycopg",
        username=role,
        password=password,
        host=host,
        port=int(os.getenv(f"{prefix}_PORT", "5432")),
        database="lab" if target else "telemetry",
        query=query,
    )


def managed_store(role: str) -> URL:
    """Opt-in tenant DB only. Never inherit administrator or observer access."""
    profile = os.getenv("DIP_STORE_PROFILE")
    ref = os.getenv("DIP_SUPABASE_REF", "")
    host = os.getenv("STORE_HOST", "")
    password = role.upper() + "_PASSWORD"
    if (
        role
        not in {
            "workspace",
            "receiver",
            "migrator",
            "dip_maintenance",
            "dip_demo_cleanup",
        }
        or os.getenv("DIP_CLOUD") != "1"
        or not re.fullmatch("[a-z0-9]{20}", ref)
        or os.getenv("STORE_PORT", "5432") != "5432"
        or any(
            (key.endswith("_PASSWORD") and key != password)
            or key
            in {
                "DATABASE_URL",
                "TARGET_HOST",
                "DIP_AGENT_TOKEN",
                "PGPASSWORD",
                "PGSERVICE",
                "PGHOSTADDR",
                "PGOPTIONS",
                "PGSERVICEFILE",
            }
            for key in os.environ
        )
    ):
        raise ValueError("Expected isolated managed tenancy configuration")
    if profile == "supabase-direct" and host == f"db.{ref}.supabase.co":
        user = role
    elif profile == "supabase-session" and re.fullmatch(
        r"aws-[0-9]+-[a-z0-9-]+\.pooler\.supabase\.com", host
    ):
        user = f"{role}.{ref}"
    else:
        raise ValueError("Invalid managed store profile or host")
    validate_cloud(role)
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=os.environ[password],
        host=host,
        port=5432,
        database="postgres",
        query={
            "connect_timeout": "5",
            "sslmode": "verify-full",
            "sslrootcert": ca_file(),
            "gssencmode": "disable",
        },
    )
