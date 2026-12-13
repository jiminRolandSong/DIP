import os
from pathlib import Path

from sqlalchemy import URL


def database(role: str) -> URL:
    target = role in {"observer", "workload"}
    prefix = "TARGET" if target else "STORE"
    host = os.getenv(f"{prefix}_HOST", "target" if target else "store")
    password = os.getenv(f"{role.upper()}_PASSWORD")
    if password is None:
        password = Path("/run/secrets", role).read_text().strip()
    if not password or not host or "," in host or "/" in host:
        raise ValueError("invalid database configuration")
    query = {"connect_timeout": "2"}
    if os.getenv("DIP_CLOUD") or os.getenv("RAILWAY_ENVIRONMENT_ID"):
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
