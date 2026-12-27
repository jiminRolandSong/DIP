"""Outbound-only PostgreSQL or MySQL agent for the disposable TLS lab."""

import argparse
import hmac
import os
import re
import sqlite3
import ssl
import time
from collections.abc import Callable
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import UUID, uuid4

from dip.adapters.base import Adapter, ProbeError, Snapshot
from dip.adapters.mysql import MySQL
from dip.adapters.postgres import Postgres
from dip.config import ca_file, database
from dip.counters import PATH, Counters
from dip.spool import Spool
from dip.telemetry import (
    HEARTBEAT,
    SAMPLES,
    Heartbeat,
    Queries,
    QueryPoint,
    Sample,
    WaitEvents,
)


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


def send(
    point: Counters | Sample | Heartbeat,
    token: str,
    context: ssl.SSLContext,
    *,
    endpoint: tuple[str, int] = ("localhost", 8444),
    marker: str | None = None,
) -> int:
    # Operator-configured destination, no proxy environment or HTTP redirect handling.
    conn = HTTPSConnection(*endpoint, context=context, timeout=3)
    try:
        conn.request(
            "POST",
            PATH
            if isinstance(point, Counters)
            else HEARTBEAT
            if isinstance(point, Heartbeat)
            else SAMPLES,
            point.model_dump_json(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        response = conn.getresponse()
        # A provider error page is not the ingress speaking. Without this check
        # its 403 would retire the credential and its 404 would discard a sample.
        if marker and response.getheader(marker) != "1":
            return 503
        return response.status
    finally:
        conn.close()


def project(row: Snapshot, token: str, source: str) -> Queries:
    """Stable only for this installation credential and database identity."""
    return Queries(
        status=row.statements,
        reset_us=int(row.statement_reset.timestamp() * 1e6)
        if row.statement_reset
        else None,
        evictions=row.eviction_count,
        truncated=row.truncated,
        groups=tuple(
            QueryPoint(
                group=UUID(
                    bytes=hmac.digest(
                        token.encode(), f"query:{source}:{g.key}".encode(), "sha256"
                    )[:16]
                ),
                calls=g.calls,
                execution_us=round(g.execution_ms * 1000),
                locks=g.lock_waits,
            )
            for g in row.groups
        ),
    )


def observe(
    adapter: Adapter, epoch: UUID, poll: int, engine: str, token: str
) -> Sample:
    tick = time.monotonic()
    base = {
        "version": 2,
        "engine": engine,
        "event_id": uuid4(),
        "epoch": epoch,
        "sequence": poll,
        "observed": int(time.time()),
        "tick": tick,
    }
    try:
        caps = adapter.probe()
        if caps.transactions != "available":
            raise ProbeError(caps.transactions)
        row = adapter.collect(tick + 10, caps)
        sample = Sample(
            **base,
            status="available",
            queries=project(row, token, caps.source_id),
            health=row.health,
            sessions=row.sessions,
            commits=row.commits,
            rollbacks=row.rollbacks,
            scope=caps.scope,
            restart=int(row.restart.timestamp() * 1e6),
            reset=int(row.reset.timestamp() * 1e6) if row.reset else None,
            target_time=int(row.target_time.timestamp()),
            activity=row.activity,
            active=row.active,
            waits=row.waits,
            wait_events=WaitEvents(
                io=row.wait_events[0],
                lwlock=row.wait_events[1],
                other=row.wait_events[2],
            )
            if row.wait_events
            else None,
        )
        if (sample.sessions or sample.health) and len(sample.model_dump_json()) > 20480:
            # Keep the original v2 transport budget. Incomplete rankings are suppressed.
            sample = sample.model_copy(
                update={
                    "queries": sample.queries.model_copy(
                        update={"truncated": True, "groups": sample.queries.groups[:64]}
                    )
                }
            )
        return sample
    except ProbeError as error:
        return Sample(**base, status=error.reason)
    except (OSError, ValueError, OverflowError):
        return Sample(**base, status="unavailable")


def run_v2(
    adapter: Adapter,
    token: str,
    context: ssl.SSLContext,
    path: Path,
    once: bool,
    engine: str,
    *,
    endpoint: tuple[str, int] = ("localhost", 8444),
    marker: str | None = None,
    shutdown: Event | None = None,
    report: Callable[[dict], object] | None = None,
) -> int:
    """Return zero only for a clean single run or a requested shutdown."""
    epoch = uuid4()
    stop = shutdown or Event()
    failed = Event()
    lock = Lock()
    queue = Spool(path, token)
    # The first heartbeat after a restart must not hide an existing backlog.
    queued, oldest, dropped = queue.stats()
    state = {
        "poll": 0,
        "status": "starting",
        "queued": queued,
        "oldest_seconds": oldest,
        "dropped": dropped,
        "storage_error": False,
    }

    def deliver(point: Sample | Heartbeat) -> int:
        try:
            status = send(point, token, context, endpoint=endpoint, marker=marker)
        except (OSError, HTTPException):
            status = 503
        if status in (401, 403):
            failed.set()
            stop.set()
        if status >= 400:
            print(f"Agent delivery status {status}", flush=True)
        return status

    def beat() -> int:
        with lock:
            point = Heartbeat(
                version=2,
                engine=engine,
                event_id=uuid4(),
                epoch=epoch,
                sequence=time.time_ns(),
                observed=int(time.time()),
                **state,
            )
        status = deliver(point)
        if report and (not once or status != 201):
            report({**state, "accepted": status == 201})
        return status

    def poll() -> None:
        point = observe(adapter, epoch, time.time_ns(), engine, token)
        with lock:
            state.update(poll=point.sequence, status=point.status)
        try:
            queue.put(point)
            with lock:
                state["storage_error"] = False
        except sqlite3.Error:
            with lock:
                state["storage_error"] = True

    def flush() -> None:
        try:
            queue.drain(deliver)
            count, age, drops = queue.stats()
            with lock:
                state.update(queued=count, oldest_seconds=age, dropped=drops)
        except sqlite3.Error:
            with lock:
                state["storage_error"] = True

    def repeat(fn: Callable[[], object], interval: int) -> None:
        try:
            while not stop.is_set():
                started = time.monotonic()
                fn()
                stop.wait(max(0.1, interval - time.monotonic() + started))
        except BaseException:
            failed.set()
            raise
        finally:
            stop.set()

    try:
        if once:
            prior_drops = queue.stats()[2]
            poll()
            status = beat()
            if status != 201:
                return 1
            flush()
            if report:
                # Final local queue state after the one-shot replay.
                report({**state, "accepted": True})
            return int(
                stop.is_set()
                or state["storage_error"]
                or state["queued"]
                or state["dropped"] != prior_drops
                or state["status"] != "available"
            )
        workers = [
            Thread(target=repeat, args=(fn, period))
            for fn, period in ((beat, 15), (flush, 2))
        ]
        for worker in workers:
            worker.start()
        try:
            repeat(poll, 15)
        finally:
            stop.set()
            for worker in workers:
                worker.join()
        return 0 if shutdown and not failed.is_set() else 1
    finally:
        queue.db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--spool", type=Path, help="Enable v2 using a private persistent directory"
    )
    parser.add_argument(
        "--engine", choices=("postgresql", "mysql"), default="postgresql"
    )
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
    adapter: Adapter
    if args.engine == "mysql":
        port = os.getenv("TARGET_PORT", "3306")
        if (
            not args.spool
            or not re.fullmatch("[0-9]{1,5}", port)
            or not 1 <= int(port) <= 65535
            or not ca_file()
        ):
            parser.error("MySQL requires v2 spool, valid port and CA")
        adapter = MySQL((int(port), os.environ["OBSERVER_PASSWORD"], ca_file()))
    else:
        adapter = Postgres(database("observer"))
    context = ssl.create_default_context(cafile=ca_file())
    try:
        if args.spool:
            return run_v2(adapter, token, context, args.spool, args.once, args.engine)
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
