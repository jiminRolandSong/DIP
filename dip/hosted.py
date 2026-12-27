"""Hosted staging agent. Environment settings, one private volume, no listener.

Collection, queueing and delivery stay in dip.agent. This module only turns a
Railway service environment into the settings that dip.remote already checks.
"""

import argparse
import json
import os
import re
import signal
import sqlite3
import ssl
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from dip.agent import run_v2
from dip.disk import DiskLog, snapshot
from dip.origin import destination
from dip.remote import DATA, Settings, installation

UID = 10001
MARKER = "X-DIP-Ingress"
HEALTH = "health.json"
FRESH = 60  # Four missed heartbeats.
FORBIDDEN = {
    "DATABASE_URL",
    "STORE_HOST",
    "RAILWAY_TOKEN",
    "RAILWAY_API_TOKEN",
    "RAILWAY_PUBLIC_DOMAIN",
    "RAILWAY_TCP_PROXY_DOMAIN",
    "SUPABASE_SERVICE_ROLE_KEY",
    "TUNNEL_TOKEN",
}


def settings(env) -> Settings:
    """Refuse a shared, public or production-like service before any connection."""
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-agent"
        or env["TARGET_HOST"] != "dip-demo-target.railway.internal"
        or env.get("TARGET_PORT", "5432") != "5432"
        or env.get("TARGET_DATABASE", "lab") != "lab"
        or env.get("RAILWAY_VOLUME_MOUNT_PATH") != str(DATA)
        or not re.fullmatch("[A-Za-z0-9_-]{43}", env.get("DIP_AGENT_TOKEN", ""))
        or not env.get("OBSERVER_PASSWORD")
        or "PRIVATE KEY" in env.get("DIP_TARGET_CA_PEM", "PRIVATE KEY")
        or "PRIVATE KEY" in env.get("DIP_CLOUD_CA_PEM", "")
        or any(
            k in FORBIDDEN
            or k.startswith(("PG", "DIP_INGRESS_"))
            or (k.endswith("_PASSWORD") and k != "OBSERVER_PASSWORD")
            for k in env
        )
    ):
        raise ValueError("Expected an isolated staging agent")
    return Settings(
        endpoint=env["DIP_ENDPOINT"],
        engine="postgresql",
        host=env["TARGET_HOST"],
        port=int(env.get("TARGET_PORT", "5432")),
        database=env.get("TARGET_DATABASE", "lab"),
    )


def drop_root(data: Path) -> None:
    """Railway mounts volumes as root. Claim the mount, then leave root for good."""
    if os.getuid() != 0:
        return
    if data.is_symlink():
        raise ValueError("unsafe volume")
    os.chown(data, UID, UID)
    data.chmod(0o700)
    os.setgroups([])
    os.setgid(UID)
    os.setuid(UID)
    # libpq looks for a client key in HOME and fails if it may not look there.
    os.environ["HOME"] = str(data)


def health(data: Path, now: float) -> dict:
    """Process liveness plus the last known collection and delivery state."""
    state = json.loads((data / HEALTH).read_text())
    delivered = state.pop("delivered")
    return {
        "alive": now - state.pop("at") < FRESH,
        "delivered_seconds": round(now - delivered) if delivered else None,
        **state,
    }


class Reporter:
    def __init__(self, data: Path, disk_log=False):
        self.disk = DiskLog(data) if disk_log else None
        self.path = data / HEALTH
        self.delivered = None

    def __call__(self, state: dict) -> None:
        if self.disk:
            self.disk()
        now = time.time()
        if state["accepted"]:
            self.delivered = now
        try:
            part = self.path.with_suffix(".part")
            part.write_text(
                json.dumps({"at": now, "delivered": self.delivered, **state})
            )
            part.replace(self.path)
        except OSError:
            pass  # A full volume already reports storage_error upstream.


def run(env, data: Path, shutdown: Event, once: bool = False, *, disk_log=False) -> int:
    config = settings(env)
    # System roots for the public Worker certificate. Only the lab overrides them.
    cloud = ssl.create_default_context(cadata=env.get("DIP_CLOUD_CA_PEM"))
    with TemporaryDirectory() as tmp, installation(data, config):
        ca = Path(tmp, "target.crt")
        ca.write_text(env["DIP_TARGET_CA_PEM"])
        ssl.create_default_context(cafile=str(ca))
        adapter = config.adapter(env["OBSERVER_PASSWORD"], str(ca))
        if env.get("DIP_DEMO_METRICS") == "1":
            adapter.health_enabled = adapter.sessions_enabled = True
        try:
            return run_v2(
                adapter,
                env["DIP_AGENT_TOKEN"],
                cloud,
                data,
                once,
                config.engine,
                endpoint=destination(config.endpoint),
                marker=MARKER,
                shutdown=shutdown,
                report=Reporter(data, disk_log),
            )
        finally:
            adapter.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Validate offline")
    group.add_argument("--health", action="store_true", help="Read local state")
    group.add_argument("--once", action="store_true", help="One poll and delivery")
    group.add_argument(
        "--disk", action="store_true", help="Read local volume metadata only"
    )
    group.add_argument(
        "--disk-log",
        action="store_true",
        help="Run normally with local disk metrics every 15 minutes",
    )
    args = parser.parse_args()
    try:
        if args.disk:
            print(json.dumps(snapshot(DATA)))
            return 0
        if args.health:
            state = health(DATA, time.time())
            print(json.dumps(state))
            return 0 if state["alive"] else 1
        config = settings(os.environ)
        if args.check:
            ssl.create_default_context(cadata=os.environ["DIP_TARGET_CA_PEM"])
            print(f"Configuration valid for {config.engine}. Connectivity not tested.")
            return 0
        drop_root(DATA)
        os.umask(0o077)
        shutdown = Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            # Event.set from a handler can deadlock with Event.wait in this thread.
            signal.signal(sig, lambda *_: Thread(target=shutdown.set).start())
        code = run(os.environ, DATA, shutdown, args.once, disk_log=args.disk_log)
        print("Agent stopped" if code == 0 else "Agent failed. Exiting", flush=True)
        return code
    except (ValueError, KeyError, OSError, sqlite3.Error, RuntimeError):
        print("Agent stopped. Check settings, trust, volume ownership or binding.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
