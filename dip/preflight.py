"""Local synthetic PostgreSQL setup. No enrollment, spool or receiver traffic."""

import argparse
import json
import os
import ssl
import tomllib
from pathlib import Path

from dip.adapters.base import ProbeError
from dip.remote import Settings, secret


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
        return caps.model_dump(
            include={
                "version",
                "scope",
                "transactions",
                "activity",
                "statements",
                "wait_attribution",
            }
        )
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
        print("PostgreSQL probe:", error.reason)
    except (ValueError, OSError):
        print("Check the private directory, settings, password file and CA.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
