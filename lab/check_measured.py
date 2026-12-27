"""Only the disposable PostgreSQL cluster created by check-managed.sh measured."""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from sqlalchemy import URL

from dip.adapters.accounts import Receiver
from dip.adapters.postgres import Postgres
from dip.agent import observe
from dip.gateway import Feed
from dip.telemetry import Heartbeat, Sample

root = Path(sys.argv[1])


def url(role, database):
    return URL.create(
        "postgresql+psycopg",
        username=role,
        password=(root / role).read_text(),
        database=database,
        host="localhost",
        port=int(sys.argv[2]),
        query={"sslmode": "verify-full", "sslrootcert": str(root / "server.crt")},
    )


target = Postgres(url("observer", "lab"))
target.health_enabled = target.sessions_enabled = True
store = Receiver(url("receiver", "postgres"))
store.verify()
epoch = uuid4()
with (
    ThreadPoolExecutor(1) as pool,
    target.connect() as holder,
    target.connect() as waiter,
):
    assert holder.execute("SHOW transaction_read_only").fetchone() == ("on",)
    sql = "SELECT pg_advisory_xact_lock(1234)"
    holder.execute(sql)
    future = pool.submit(waiter.execute, sql)
    try:
        for _ in range(8):
            time.sleep(0.05)
            point = observe(target, epoch, 1, "postgresql", "synthetic")
            if point.sessions and getattr(point.sessions, "links", None):
                break
        assert point.health and point.health.size_bytes
        assert point.sessions.visibility == "visible" and point.sessions.links
        body = point.model_dump_json()
        assert "advisory" not in body and len(body) < 20480
    finally:
        holder.rollback()
    future.result()
beat = Heartbeat(
    version=2,
    engine="postgresql",
    event_id=uuid4(),
    epoch=epoch,
    sequence=1,
    observed=point.observed,
    poll=1,
    status="available",
    queued=0,
    oldest_seconds=0,
    dropped=0,
    storage_error=False,
)
assert store.push("a" * 64, beat) == 201
assert store.push("a" * 64, Sample.model_validate_json(body)) == 201
assert store.push("a" * 64, point) == 200
feed = Feed(measured=True)
feed.record(point)
m = feed.snapshot(point.observed)["measured"]
assert len(m["links"]) == 1 and m["counts"]["lock_waiters"] == 1
print(
    "Verified synthetic read-only blocking, health, receiver acceptance and replay deduplication.",
    len(body),
    "bytes",
)
