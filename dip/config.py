import os
from pathlib import Path

from sqlalchemy import URL


def _cloud() -> bool:
    return bool(os.getenv("DIP_CLOUD") or os.getenv("RAILWAY_ENVIRONMENT_ID"))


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
    ca = Path(os.getenv("DIP_CA_FILE", ""))
    if not ca.is_file() or not os.access(ca, os.R_OK):
        invalid.add("DIP_CA_FILE")
    if invalid:
        raise ValueError(
            "Missing or invalid cloud database settings: " + ", ".join(sorted(invalid))
        )


def database(role: str) -> URL:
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
        query.update(sslmode="verify-full", sslrootcert=os.environ["DIP_CA_FILE"])
    return URL.create(
        "postgresql+psycopg",
        username=role,
        password=password,
        host=host,
        port=int(os.getenv(f"{prefix}_PORT", "5432")),
        database="lab" if target else "telemetry",
        query=query,
    )
