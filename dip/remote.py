"""Explicit outbound-only profile. Local agent defaults are independent."""

import argparse
import fcntl
import hashlib
import os
import re
import sqlite3
import ssl
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import URL

from dip.adapters.base import Adapter
from dip.adapters.mysql import MySQL
from dip.adapters.postgres import Postgres
from dip.agent import run_v2

ROOT = Path("/run/dip")
DATA = Path("/var/lib/dip")


def hostname(value: str) -> str:
    if len(value) > 253 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
        for part in value.split(".")
    ):
        raise ValueError("invalid DNS name")
    return value


def destination(url: str) -> tuple[str, int]:
    match = re.fullmatch(r"https://([a-z0-9.-]+)(?::([1-9][0-9]{0,4}))?/?", url)
    if not match or int(match[2] or 443) > 65535:
        raise ValueError("expected an HTTPS origin")
    return hostname(match[1]), int(match[2] or 443)


class Settings(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, hide_input_in_errors=True
    )
    endpoint: str
    engine: Literal["postgresql", "mysql"]
    host: str
    port: int = Field(ge=1, le=65535)
    database: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_-]{0,62}$")

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        return hostname(value)

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        destination(value)
        return value

    def adapter(self, password: str, ca: str) -> Adapter:
        if self.engine == "mysql":
            return MySQL(
                (self.port, password, ca), host=self.host, schema=self.database
            )
        return Postgres(
            URL.create(
                "postgresql+psycopg",
                username="observer",
                password=password,
                host=self.host,
                port=self.port,
                database=self.database,
                query={
                    "sslmode": "verify-full",
                    "sslrootcert": ca,
                    "connect_timeout": "2",
                    "gssencmode": "disable",
                },
            )
        )


def secret(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("private files required")
    value = path.read_text().rstrip("\r\n")
    if not value or any(c in value for c in "\r\n\0"):
        raise ValueError("invalid secret")
    return value


def load(root: Path) -> tuple[Settings, str, ssl.SSLContext, Adapter]:
    if any(
        k.startswith(("PG", "RAILWAY_"))
        or k.endswith("_PASSWORD")
        or k in {"DATABASE_URL", "STORE_HOST", "DIP_AGENT_TOKEN", "OBSERVER_PASSWORD"}
        for k in os.environ
    ):
        raise ValueError("isolated configuration required")
    config = Settings.model_validate(tomllib.loads((root / "agent.toml").read_text()))
    token = secret(root / "token")
    if not re.fullmatch("[A-Za-z0-9_-]{43}", token):
        raise ValueError("invalid token")
    cloud = root / "cloud.crt"
    target = root / "target.crt"
    if cloud.samefile(target) or any(
        "PRIVATE KEY" in p.read_text() for p in (cloud, target)
    ):
        raise ValueError("separate trust files required")
    context = ssl.create_default_context(cafile=str(cloud))
    ssl.create_default_context(cafile=str(target))
    return (
        config,
        token,
        context,
        config.adapter(secret(root / "password"), str(target)),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--once", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        config, token, context, adapter = load(ROOT)
        if args.check:
            print("Configuration valid. Connectivity not tested.")
            return 0
        if DATA.stat().st_mode & 0o077 or DATA.stat().st_uid != os.getuid():
            raise ValueError("private volume required")
        binding_file = DATA / "owner.lock"
        if binding_file.is_symlink():
            raise ValueError("unsafe installation binding")
        with binding_file.open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lock.seek(0)
            binding = hashlib.sha256(config.model_dump_json().encode()).hexdigest()
            previous = lock.read()
            if previous and previous != binding:
                raise ValueError("installation changed")
            if not previous:
                lock.write(binding)
                lock.flush()
                os.fsync(lock.fileno())
            try:
                return run_v2(
                    adapter,
                    token,
                    context,
                    DATA,
                    args.once,
                    config.engine,
                    endpoint=destination(config.endpoint),
                )
            finally:
                adapter.close()
    except (ValueError, OSError, sqlite3.Error, RuntimeError):
        print(
            "Agent stopped. Check configuration, trust files and private volume ownership or binding."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
