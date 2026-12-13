"""Seven-day store-only fixture with actual loopback reads and runtime permissions."""

import json
import time
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlencode
from uuid import uuid4

import psycopg
import uvicorn
from fastapi import FastAPI
from psycopg.types.json import Jsonb

from dip.collector import prune, slot_for
from dip.history import router as metrics
from dip.insights import router as insights
from dip.repository import repository

from .common import cli, connect, emit, endpoint

SLOTS = 40320
GROUPS = 100


def seed(db: psycopg.Connection, end: datetime) -> None:
    tid, gen = uuid4(), uuid4()
    start = end - timedelta(seconds=15 * (SLOTS - 1))
    if db.execute("SELECT FROM public.target LIMIT 1").fetchone():
        raise ValueError("empty store required")
    db.execute(
        "INSERT INTO public.target VALUES (%s,'primary','fixture',%s,'{}')", (tid, gen)
    )
    db.execute(
        """INSERT INTO public.query_group
        SELECT gen_random_uuid(),%s,%s,'fixture-'||n FROM generate_series(1,100) n""",
        (tid, gen),
    )
    quality = Jsonb(
        {
            "transactions": "available",
            "activity": "available",
            "statements": "available",
            "scope": "database",
            "wait_attribution": "available",
            "clock_skew": False,
            "truncated": False,
        }
    )
    db.execute(
        """INSERT INTO public.sample
        (id,target_id,slot_utc,captured_at,epoch,tick,elapsed_ms,restart,statement_reset,eviction_count,quality,analysis_state)
        SELECT gen_random_uuid(),%s,t,t,%s,n*15,1,%s,%s,0,%s,
        CASE WHEN extract(second FROM t)=0 THEN 'complete' ELSE 'skipped' END
        FROM (SELECT n,%s::timestamptz+n*interval '15 seconds' t FROM generate_series(0,40319) n) x""",
        (tid, gen, start, start, quality, start),
    )
    db.execute("""INSERT INTO public.database_point (sample_id,commits,rollbacks,active_count,lock_wait_count)
        SELECT id,tick::bigint,0,1,0 FROM public.sample""")
    db.execute("""INSERT INTO public.assessment
        SELECT gen_random_uuid(),id,'1',slot_utc-interval '6 minutes',slot_utc,
        '{"status":"no_match","reason":null,"eligible":100}'::jsonb
        FROM public.sample WHERE analysis_state='complete' AND tick>=360""")
    for i in range(0, SLOTS, 480):
        db.execute(
            """INSERT INTO public.group_point (sample_id,group_id,calls,total_exec_ms,lock_wait_count)
            SELECT s.id,g.id,s.tick::bigint,2*s.tick,0
            FROM public.sample s CROSS JOIN public.query_group g
            WHERE s.slot_utc>=%s AND s.slot_utc<%s""",
            (
                start + timedelta(seconds=i * 15),
                start + timedelta(seconds=(i + 480) * 15),
            ),
        )
    count = db.execute("SELECT count(*) FROM public.group_point").fetchone()[0]
    if count != SLOTS * GROUPS:
        raise RuntimeError("short fixture")
    sizes = db.execute("""SELECT relname,pg_table_size(oid),pg_indexes_size(oid) FROM pg_class
          WHERE relnamespace='public'::regnamespace AND relkind='r' ORDER BY relname""").fetchall()
    emit(points=count, table_and_index_bytes=sizes, end=end.isoformat())


def benchmark(engine, end: datetime) -> None:
    # Mount only production read routers. No collector, workload or target access.
    app = FastAPI()
    app.state.store = engine
    app.include_router(metrics)
    app.include_router(insights)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=8765, log_level="critical", access_log=False
        )
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    http = HTTPConnection("127.0.0.1", 8765, timeout=12)
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        query = urlencode(
            {"from": (end - timedelta(hours=1)).isoformat(), "to": end.isoformat()}
        )
        for route in ("metrics", "queries", "findings"):
            times = []
            for _ in range(101):
                t = time.perf_counter()
                http.request("GET", f"/api/v1/{route}?{query}")
                resp = http.getresponse()
                raw = resp.read()
                times.append(round((time.perf_counter() - t) * 1000, 3))
                if resp.status != 200 or len(json.loads(raw)["items"]) != 50:
                    raise RuntimeError("unexpected page")
            emit(
                route=route,
                first_ms=times[0],
                warm_ms=times[1:],
                p95_ms=sorted(times[1:])[94],
            )
    finally:
        http.close()
        server.should_exit = True
        thread.join(timeout=10)


def run() -> None:
    end = slot_for(datetime.now(UTC))
    with connect("runtime") as db:
        seed(db, end)
        # Repository-only diagnostic on the synthetic fixture. Record index
        # names, never SQL, parameters or raw plans.
        plan = db.execute(
            """EXPLAIN (FORMAT JSON)
            SELECT p.calls FROM public.sample s
            JOIN public.group_point p ON p.sample_id = s.id
            WHERE s.target_id = (SELECT id FROM public.target WHERE alias='primary')
              AND s.slot_utc BETWEEN %s AND %s""",
            (end - timedelta(hours=1), end),
        ).fetchone()[0][0]["Plan"]
        nodes = [plan]
        indexes = []
        while nodes:
            node = nodes.pop()
            nodes.extend(node.get("Plans", []))
            if "Index Name" in node:
                indexes.append(node["Index Name"])
        emit(history_indexes=sorted(indexes))
    engine = repository(endpoint("runtime"))
    try:
        benchmark(engine, end)
        t = time.perf_counter()
        with engine.begin() as conn:
            # Expire one hour as in the hourly collector maintenance job.
            removed = prune(conn, end + timedelta(hours=1, seconds=15))
        emit(pruned=removed, prune_ms=(time.perf_counter() - t) * 1000)
        if removed != 240:
            raise RuntimeError("prune count")
    finally:
        engine.dispose()


if __name__ == "__main__":
    cli(run)
