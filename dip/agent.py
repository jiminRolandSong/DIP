"""Outbound-only PostgreSQL agent for the disposable TLS lab."""

import argparse
import os
import re
import ssl
import time
from http.client import HTTPException, HTTPSConnection

from dip.adapters.base import Adapter, ProbeError
from dip.adapters.postgres import Postgres
from dip.config import ca_file, database
from dip.counters import PATH, Counters


def collect(adapter: Adapter) -> Counters:
    deadline = time.monotonic() + 10
    capabilities = adapter.probe()
    if capabilities.transactions != "available":
        raise ProbeError("unavailable")
    point = adapter.collect(deadline, capabilities)
    return Counters(
        slot=int(point.target_time.timestamp()) // 15 * 15,
        commits=point.commits,
        rollbacks=point.rollbacks,
    )


def send(point: Counters, token: str, context: ssl.SSLContext) -> int:
    # Fixed destination, no proxy environment or HTTP redirect handling.
    conn = HTTPSConnection("localhost", 8444, context=context, timeout=3)
    try:
        conn.request(
            "POST",
            PATH,
            point.model_dump_json(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        return conn.getresponse().status
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    token = os.getenv("DIP_AGENT_TOKEN", "")
    if (
        not re.fullmatch("[A-Za-z0-9_-]{43}", token)
        or os.getenv("DIP_CLOUD") != "1"
        or os.getenv("TARGET_HOST") != "localhost"
        or not os.getenv("OBSERVER_PASSWORD")
        or any(
            k.startswith("RAILWAY_")
            or k in {"DATABASE_URL", "PGPASSWORD", "STORE_HOST"}
            or (k.endswith("_PASSWORD") and k != "OBSERVER_PASSWORD")
            for k in os.environ
        )
    ):
        parser.error("Expected isolated local agent credentials")
    adapter = Postgres(database("observer"))
    context = ssl.create_default_context(cafile=ca_file())
    try:
        while True:
            started = time.monotonic()
            try:
                status = send(collect(adapter), token, context)
            except (ProbeError, OSError, HTTPException, ValueError):
                status = 503
            print(f"Agent delivery status {status}", flush=True)
            if args.once or status in (401, 403):
                return 0 if status == 201 else 1
            time.sleep(max(1, 15 - (time.monotonic() - started)))
    finally:
        adapter.close()


if __name__ == "__main__":
    raise SystemExit(main())
