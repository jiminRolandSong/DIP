"""Local PostgreSQL agent. Installation never starts a worker."""

import argparse
import json
import os
import shutil
import socket
import sqlite3
import time
from pathlib import Path

from dip.adapters.base import ProbeError
from dip.agent import run_v2
from dip.disk import snapshot
from dip.hosted import Reporter, health
from dip.origin import destination
from dip.preflight import initialize, probe
from dip.remote import Settings, installation, load, secret


def install(args):
    config = Settings(
        endpoint=args.endpoint,
        engine="postgresql",
        host=args.host,
        port=args.port,
        database=args.database,
    )
    root = args.directory
    if any((parent / ".git").exists() for parent in root.resolve().parents):
        raise ValueError("Keep credentials outside checkouts")
    if args.target_ca.samefile(args.cloud_ca):
        raise ValueError("Separate trust required")
    root.mkdir(mode=0o700)
    try:
        profile = root / "profile"
        initialize(profile, config)
        (root / "data").mkdir(mode=0o700)
        for name, source in (
            ("target.crt", args.target_ca),
            ("cloud.crt", args.cloud_ca),
            ("password", args.password_file),
            ("token", args.token_file),
        ):
            if (
                source.is_symlink()
                or not source.is_file()
                or source.stat().st_size > 1048576
            ):
                raise ValueError("Invalid input")
            if name in ("password", "token"):
                secret(source)
            target = profile / name
            with target.open("xb") as out:
                os.fchmod(out.fileno(), 0o600)
                out.write(source.read_bytes())
        if (profile / "target.crt").read_bytes() == (
            profile / "cloud.crt"
        ).read_bytes():
            raise ValueError("Duplicate CA")
        _, _, _, adapter = load(profile)
        adapter.close()
    except BaseException:
        # Only the new private tree created by this invocation.
        shutil.rmtree(root)
        raise
    print("Installed offline. Run doctor before starting the agent.")


def private(path):
    if (
        path.is_symlink()
        or not path.is_dir()
        or path.stat().st_mode & 0o077
        or path.stat().st_uid != os.getuid()
    ):
        raise ValueError("Private directory required")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="dip-agent", description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    for command in ("status", "doctor", "run"):
        action = sub.add_parser(command)
        action.add_argument("directory", type=Path)
        if command == "doctor":
            action.add_argument(
                "--receiver-tls",
                action="store_true",
                help="Check receiver TLS without sending credentials",
            )
        if command == "run":
            action.add_argument(
                "--once",
                action="store_true",
                help="Send one heartbeat and sample, then exit",
            )
            action.add_argument(
                "--health",
                action="store_true",
                help="Include database health counters for an upgraded private workspace",
            )
            action.add_argument(
                "--sessions",
                action="store_true",
                help="Include bounded PostgreSQL session aggregates for private workspaces",
            )
            action.add_argument("--disk-log", action="store_true")
    action = sub.add_parser("install")
    action.add_argument("directory", type=Path)
    for flag in ("endpoint", "host", "database"):
        action.add_argument("--" + flag, required=True)
    action.add_argument("--port", type=int, default=5432)
    for flag in ("target-ca", "cloud-ca", "password-file", "token-file"):
        action.add_argument("--" + flag, required=True, type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    root = args.directory
    profile = root / "profile"
    data = root / "data"
    try:
        if args.command == "install":
            install(args)
            return 0
        for path in (root, profile, data):
            private(path)
        if args.command == "status":
            result = {"disk": snapshot(data), "heartbeat": "unknown"}
            path = data / "health.json"
            if (
                not path.is_symlink()
                and path.is_file()
                and path.stat().st_size <= 16384
            ):
                state = health(data, time.time())
                result["heartbeat"] = "recent" if state["alive"] else "stale"
                if state.get("status") in (
                    "available",
                    "starting",
                    "unavailable",
                    "denied",
                    "timeout",
                    "unsupported",
                    "restricted",
                    "absent",
                ):
                    result["collection"] = state["status"]
                for field in (
                    "queued",
                    "dropped",
                    "oldest_seconds",
                    "delivered_seconds",
                    "storage_error",
                    "accepted",
                ):
                    if type(state.get(field)) in (int, bool):
                        result[field] = state[field]
            print(json.dumps(result))
            return (
                0
                if result["heartbeat"] == "recent"
                and result.get("accepted") is True
                and result.get("storage_error") is False
                and result.get("collection") == "available"
                else 1
            )
        for name in ("agent.toml", "target.crt", "cloud.crt", "password", "token"):
            if (profile / name).is_symlink() or not (profile / name).is_file():
                raise ValueError("Invalid input")
        config, token, context, adapter = load(profile)
        try:
            if config.engine != "postgresql":
                raise ValueError("Expected PostgreSQL")
            if args.command == "doctor":
                report = {
                    "target": probe(profile),
                    "receiver": "offline configuration only",
                }
                if args.receiver_tls:
                    host, port = destination(config.endpoint)
                    try:
                        with (
                            socket.create_connection((host, port), timeout=3) as raw,
                            context.wrap_socket(raw, server_hostname=host),
                        ):
                            report["receiver"] = "TLS verified, authentication untested"
                    except OSError:
                        print("Receiver transport or TLS verification failed.")
                        return 2
                print(json.dumps(report))
                return 0
            adapter.health_enabled = args.health
            adapter.sessions_enabled = args.sessions
            with installation(data, config):
                adapter.probe()
                return run_v2(
                    adapter,
                    token,
                    context,
                    data,
                    args.once,
                    config.engine,
                    endpoint=destination(config.endpoint),
                    report=Reporter(data, args.disk_log),
                )
        finally:
            adapter.close()
    except ProbeError as error:
        print("PostgreSQL probe:", error.reason)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, TypeError):
        print(
            "Check profile, separate trust files, credentials and private data directory."
        )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
