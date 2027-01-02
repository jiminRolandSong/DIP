"""Local synthetic PostgreSQL setup. No enrollment, spool or receiver traffic."""

import argparse
import json
import os
import ssl
import tomllib
from pathlib import Path

from dip.adapters.base import ProbeError
from dip.remote import Settings, secret

REFUSED = {
    "superuser": "Role is a superuser. Use a dedicated observer, never an admin login.",
    "role_attributes": "Role can create roles or databases, replicate or bypass row security. Remove it with ALTER ROLE observer NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS.",
    "database_create": "Role can create schemas in this database. Revoke CREATE ON DATABASE from the observer or PUBLIC.",
    "schema_create": "Role can create objects in a schema. Databases upgraded from PostgreSQL 14 or older often allow this. Check your applications, then REVOKE CREATE ON SCHEMA public FROM PUBLIC.",
    "temp": "Role holds TEMP directly or through another role. Revoke that grant from the role. Only the PUBLIC default is accepted.",
    "membership": "Role is a member of another role. Revoke that membership. Only the built-in statistics roles are accepted.",
}
WARNINGS = {
    "public_temp": "PUBLIC may create temporary tables here, the PostgreSQL default. Accepted, because DIP sessions are read-only. A stolen observer password could fill disk space with them. To close it, check your applications first, then REVOKE TEMP ON DATABASE ... FROM PUBLIC.",
}
NEXT = {
    "restricted": "Query statistics of other logins are hidden. The database owner can review and run dip/observer-functions.sql, which returns numbers only.",
    "absent": "pg_stat_statements is not installed in this database. The database owner can add it to shared_preload_libraries, restart and run CREATE EXTENSION pg_stat_statements.",
    "denied": "The observer cannot read pg_stat_statements. Grant USAGE on the schema that holds the extension.",
    "unsupported": "pg_stat_statements is installed but not loaded or tracking is off. Check shared_preload_libraries and pg_stat_statements.track.",
}


def refusal(error: ProbeError) -> str:
    """Fixed sentences only. Raw database errors stay hidden."""
    lines = [f"PostgreSQL probe: {error.reason}"]
    lines += [f"- {REFUSED[code]}" for code in error.grants]
    return "\n".join(lines)


def initialize(root: Path, settings: Settings):
    root.mkdir(mode=0o700)
    with (root / "agent.toml").open("x") as out:
        for key, value in settings.model_dump().items():
            print(f"{key} = {json.dumps(value)}", file=out)


def probe(root: Path):
    if any(k.startswith("PG") for k in os.environ):
        raise ValueError("Isolate libpq settings")
    if (
        root.is_symlink()
        or root.stat().st_uid != os.getuid()
        or root.stat().st_mode & 0o077
    ):
        raise ValueError("Private directory required")
    config = root / "agent.toml"
    ca = root / "target.crt"
    if any(p.is_symlink() or not p.is_file() for p in (config, ca)):
        raise ValueError("Regular files required")
    cfg = Settings.model_validate(tomllib.loads(config.read_text()))
    if cfg.engine != "postgresql" or "PRIVATE KEY" in ca.read_text():
        raise ValueError("Expected PostgreSQL and public CA")
    ssl.create_default_context(cafile=str(ca))
    adapter = cfg.adapter(secret(root / "password"), str(ca))
    try:
        caps = adapter.probe()
        report = caps.model_dump(
            include={
                "version",
                "scope",
                "transactions",
                "activity",
                "statements",
                "wait_attribution",
            }
        )
        if caps.statements in NEXT:
            report["next_step"] = NEXT[caps.statements]
        if adapter.warnings:
            report["warnings"] = [WARNINGS[code] for code in adapter.warnings]
        return report
    finally:
        adapter.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--init", action="store_true")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--database")
    parser.add_argument("--endpoint")
    args = parser.parse_args(argv)
    try:
        if args.init:
            initialize(
                args.directory,
                Settings(
                    engine="postgresql",
                    host=args.host,
                    port=args.port,
                    database=args.database,
                    endpoint=args.endpoint,
                ),
            )
            print("Profile created. Supply private password and target.crt locally.")
        else:
            if any((args.host, args.database, args.endpoint)) or args.port != 5432:
                raise ValueError("Use profile only")
            print(json.dumps(probe(args.directory)))
        return 0
    except ProbeError as error:
        print(refusal(error))
    except (ValueError, OSError):
        print("Check the private directory, settings, password file and CA.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
