"""Bounded pgbench phases against one dedicated synthetic target.

Off unless DIP_WORKLOAD_ENABLED is exactly 1. The destination is fixed, the
server must prove a matching identity, and every limit below has a hard cap.
"""

import json
import os
import re
import signal
import subprocess
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

import psycopg

from dip.schedule import DEFAULT, Phase, at, parse

HOST = "dip-demo-target.railway.internal"
SCRIPT = Path(__file__).with_name("tx.sql")
LOCK = 0x4449503232  # "DIP22"
ACCOUNTS, ROWS = 100_000, 100
TIMEOUTS = (
    "-c statement_timeout=8000 -c lock_timeout=5000 "
    "-c idle_in_transaction_session_timeout=5000"
)


@dataclass(frozen=True)
class Load:
    rate: int  # Offered transactions per second.
    clients: int
    span: int  # Accounts hashed per transaction. Sets CPU per call.
    keys: int  # Rows competed for. One row serializes every client.
    hold: int  # Milliseconds between the update and the commit.


LOADS = {
    "baseline": Load(2, 2, 5_000, ROWS, 0),
    "surge": Load(8, 4, 5_000, ROWS, 0),
    "latency": Load(2, 2, 90_000, ROWS, 0),
    "contention": Load(4, 4, 5_000, 1, 300),
    "recovery": Load(2, 2, 5_000, ROWS, 0),
}


@dataclass(frozen=True)
class Config:
    identity: str
    password: str
    ca: str
    phases: tuple[tuple[str, int], ...]
    seed: int
    max_rate: int
    max_mb: int
    max_hours: int
    deadline: float | None  # Unix time. A restart cannot move it.


# Each query reads at most a small indexed range of the existing synthetic table.
LIGHT_READS = (
    "SELECT v FROM synthetic.demo_row WHERE id = 1",
    "SELECT sum(v) FROM synthetic.demo_row WHERE id BETWEEN 1 AND 20",
    "SELECT max(v) FROM synthetic.demo_row WHERE id BETWEEN 21 AND 60",
    "SELECT avg(v) FROM synthetic.demo_row WHERE id BETWEEN 1 AND 100",
)


class Halt(Exception):
    """A limit or identity check failed. The message holds no server detail."""


def number(env, key: str, default: int, low: int, high: int) -> int:
    value = env.get(key, str(default))
    if not re.fullmatch("[0-9]{1,9}", value) or not low <= int(value) <= high:
        raise ValueError(f"{key} is out of range")
    return int(value)


def deadline(env) -> float | None:
    value = env.get("DIP_WORKLOAD_UNTIL")
    if value is None:
        return None
    try:
        end = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError("DIP_WORKLOAD_UNTIL is not a UTC time") from None
    return end.replace(tzinfo=UTC).timestamp()


def configure(env) -> Config:
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-workload"
        or env.get("TARGET_HOST") != HOST
        or not re.fullmatch("dipdemo-[a-f0-9]{16}", env.get("DIP_DEMO_ID", ""))
        or not env.get("WORKLOAD_PASSWORD")
        or "PRIVATE KEY" in env.get("DIP_TARGET_CA_PEM", "PRIVATE KEY")
        or any(
            k
            in {
                "DATABASE_URL",
                "STORE_HOST",
                "DIP_AGENT_TOKEN",
                "DIP_STORE_PROFILE",
                "RAILWAY_TOKEN",
                "RAILWAY_API_TOKEN",
                "RAILWAY_PUBLIC_DOMAIN",
                "RAILWAY_TCP_PROXY_DOMAIN",
            }
            # The base image is Python, so any PG variable is an override.
            or k.startswith(("PG", "DIP_INGRESS_", "SUPABASE_"))
            or (k.endswith("_PASSWORD") and k != "WORKLOAD_PASSWORD")
            for k in env
        )
    ):
        raise ValueError("Expected an isolated staging workload")
    light = env.get("DIP_SCHEDULE") == "light"
    if light and not env.get("DIP_WORKLOAD_UNTIL"):
        raise ValueError("Light mode requires an absolute deadline")
    return Config(
        identity=env["DIP_DEMO_ID"],
        password=env["WORKLOAD_PASSWORD"],
        ca=env["DIP_TARGET_CA_PEM"],
        phases=() if light else parse(env.get("DIP_SCHEDULE", DEFAULT)),
        seed=number(env, "DIP_WORKLOAD_SEED", 42, 0, 1_000_000),
        max_rate=number(env, "DIP_WORKLOAD_MAX_TPS", 10, 1, 20),
        max_mb=number(env, "DIP_WORKLOAD_MAX_MB", 256, 32, 1024),
        max_hours=number(env, "DIP_WORKLOAD_MAX_HOURS", 0, 0, 720),
        deadline=deadline(env),
    )


def emit(**values) -> None:
    print(json.dumps({"utc": datetime.now(UTC).isoformat(), **values}), flush=True)


def verify(conn: psycopg.Connection, config: Config) -> None:
    """Read-only proof of the destination. Runs before the first write."""
    row = conn.execute("""
        SELECT current_setting('cluster_name'), current_database(), current_user,
               rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
                 OR EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid),
               (SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()),
               -- Catalog lookups, because this login cannot use every schema.
               NOT EXISTS (SELECT FROM pg_namespace WHERE nspname = 'tenancy')
                 AND NOT EXISTS (SELECT FROM pg_class WHERE relname = 'alembic_version'),
               EXISTS (SELECT FROM pg_class WHERE relname = 'control' AND relnamespace =
                 (SELECT oid FROM pg_namespace WHERE nspname = 'demo'))
        FROM pg_roles r WHERE rolname = current_user
    """).fetchone()
    if row != (config.identity, "lab", "workload", False, True, True, True):
        raise Halt("Unexpected database identity")
    marker, writable = conn.execute("""
        SELECT (SELECT identity FROM demo.control),
               has_table_privilege('demo.control', 'INSERT,UPDATE,DELETE,TRUNCATE')
    """).fetchone()
    if marker != config.identity or writable:
        raise Halt("Unexpected database identity")


def allowed(conn: psycopg.Connection) -> bool:
    row = conn.execute("SELECT enabled FROM demo.control").fetchone()
    return bool(row and row[0])


class Runner:
    def __init__(self, config: Config, ca: str, stop: Event, host: str = HOST):
        self.config, self.ca, self.stop, self.host = config, ca, stop, host

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(
            host=self.host,
            port=5432,
            dbname="lab",
            user="workload",
            password=self.config.password,
            sslmode="verify-full",
            sslrootcert=self.ca,
            gssencmode="disable",
            connect_timeout=3,
            autocommit=True,
            application_name="dip-workload-control",
            options=TIMEOUTS
            + (
                " -c default_transaction_read_only=on" if not self.config.phases else ""
            ),
            # Notice a dead server within seconds. Losing control stops the load.
            tcp_user_timeout=4000,
        )

    def pgbench(self, *args: str) -> subprocess.Popen:
        return subprocess.Popen(
            ["/opt/pgbench/pgbench", "-h", self.host, "-U", "workload", *args, "lab"],
            env={
                # The image keeps pgbench and its libraries apart from Python's.
                "LD_LIBRARY_PATH": "/opt/pgbench",
                "PGPASSWORD": self.config.password,
                "PGSSLMODE": "verify-full",
                "PGSSLROOTCERT": self.ca,
                "PGGSSENCMODE": "disable",
                "PGCONNECT_TIMEOUT": "3",
                "PGAPPNAME": "dip-workload",
                "PGOPTIONS": TIMEOUTS,
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # Can quote SQL and server names.
            text=True,
        )

    @staticmethod
    def end(child: subprocess.Popen) -> None:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.kill()
        child.communicate()

    def supervise(self, child, conn, seconds: float) -> str | None:
        """Wait for one child. Any reason to stop ends its sessions promptly."""
        deadline = time.monotonic() + seconds
        try:
            while child.poll() is None:
                if self.stop.wait(1):
                    return "stopped"
                if not allowed(conn):
                    return "disabled"
                if time.monotonic() > deadline:
                    return "overran"
            return None
        finally:
            if child.poll() is None:
                self.end(child)

    def seed(self, conn: psycopg.Connection) -> None:
        """Idempotent. An interrupted load leaves a wrong count and is redone."""
        ready = conn.execute(
            "SELECT to_regclass('pgbench_accounts') IS NOT NULL AND to_regclass('demo_row') IS NOT NULL"
        ).fetchone()[0]
        if ready and conn.execute(
            "SELECT (SELECT count(*) FROM pgbench_accounts), (SELECT count(*) FROM demo_row)"
        ).fetchone() == (ACCOUNTS, ROWS):
            return
        child = self.pgbench("-i", "-s", "1", "-q")
        if (why := self.supervise(child, conn, 60)) or child.returncode:
            raise Halt(f"Seeding {why or 'failed'}")
        with conn.transaction():
            conn.execute("DROP TABLE IF EXISTS demo_row")
            # Free space on each page lets repeated updates reuse it.
            conn.execute(
                "CREATE TABLE demo_row (id int PRIMARY KEY, v bigint NOT NULL) WITH (fillfactor = 20)"
            )
            conn.execute(
                "INSERT INTO demo_row SELECT g, 0 FROM generate_series(1, %s) g",
                (ROWS,),
            )
        emit(event="seeded", accounts=ACCOUNTS)

    def command(self, load: Load, phase: Phase) -> list[str]:
        seed = self.config.seed + phase.cycle * 100 + phase.index
        return [
            "-n",
            "-f",
            str(SCRIPT),
            f"--rate={min(load.rate, self.config.max_rate)}",
            "--latency-limit=5000",  # Skip late work instead of bursting later.
            f"--client={load.clients}",
            "--jobs=1",
            f"--time={phase.left}",
            f"--random-seed={seed}",
            *(f"--define={k}={getattr(load, k)}" for k in ("span", "keys", "hold")),
        ]

    def phase(self, conn: psycopg.Connection, phase: Phase) -> None:
        verify(conn, self.config)
        size = conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]
        if size > self.config.max_mb * 1_000_000:
            raise Halt("Storage budget exceeded")
        load = LOADS.get(phase.name)
        emit(phase=phase.name, seconds=phase.left, database_bytes=size)
        if not load:
            end = time.monotonic() + phase.left
            while time.monotonic() < end and allowed(conn):
                if self.stop.wait(min(2, max(0.1, end - time.monotonic()))):
                    return
            return
        child = self.pgbench(*self.command(load, phase))
        # Popen buffers the short summary in the pipe. It cannot fill it.
        why = self.supervise(child, conn, phase.left + 15)
        if why:
            emit(phase=phase.name, result=why)
            return
        text = child.communicate()[0]
        done = re.search(r"actually processed: (\d+)", text)
        lost = re.search(r"failed transactions: (\d+)", text)
        emit(
            phase=phase.name,
            result="failed" if child.returncode else "complete",
            transactions=int(done[1]) if done else None,
            failed=int(lost[1]) if lost else None,
        )
        if child.returncode:
            # Do not hammer a target that just rejected every client.
            self.stop.wait(5)

    def light(self, conn, until: float) -> None:
        """Use a single read-only session. Never seed or invoke pgbench."""
        if conn.execute("SHOW transaction_read_only").fetchone() != ("on",):
            raise Halt("Expected a read-only demo session")
        step = 0
        while not self.stop.is_set() and time.monotonic() < until:
            if not allowed(conn):
                emit(event="paused", reason="kill switch")
                return
            if step % 60 == 0:
                start = time.monotonic()
                wall = time.time()
                stamp, size = conn.execute(
                    "SELECT extract(epoch FROM clock_timestamp()), pg_database_size(current_database())"
                ).fetchone()
                elapsed = time.monotonic() - start
                if size > self.config.max_mb * 1_000_000:
                    raise Halt("Storage budget exceeded")
                if abs(time.time() - wall - elapsed) < 0.05:
                    emit(
                        event="clock probe",
                        target_minus_runner_ms=round(
                            (float(stamp) - wall - elapsed / 2) * 1000
                        ),
                        round_trip_ms=round(elapsed * 1000),
                    )
            if time.monotonic() >= until or self.stop.is_set():
                return
            conn.execute(LIGHT_READS[step % len(LIGHT_READS)]).fetchone()
            step += 1
            self.stop.wait(max(0, min(2, until - time.monotonic())))

    def session(self, until: float) -> None:
        with self.connect() as conn:
            verify(conn, self.config)
            if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()[
                0
            ]:
                raise Halt("Another generator holds the target")
            if not self.config.phases:
                self.light(conn, until)
                if not self.stop.is_set() and time.monotonic() < until:
                    self.stop.wait(min(30, max(0, until - time.monotonic())))
                return
            if allowed(conn):
                self.seed(conn)
            paused = False
            while not self.stop.is_set() and time.monotonic() < until:
                if not allowed(conn):
                    if not paused:
                        emit(event="paused", reason="kill switch")
                    paused = True
                    self.stop.wait(5)
                    continue
                paused = False
                phase = at(self.config.phases, time.time())
                left = max(1, int(min(phase.left, until - time.monotonic())))
                self.phase(conn, replace(phase, left=left))

    def run(self) -> int:
        hours, deadline = self.config.max_hours, self.config.deadline
        until = time.monotonic() + hours * 3600 if hours else float("inf")
        if deadline is not None:
            # The hours count from this process. The deadline survives restarts.
            until = min(until, time.monotonic() + deadline - time.time())
        delay = 1
        while not self.stop.is_set() and time.monotonic() < until:
            started = time.monotonic()
            try:
                self.session(until)
            except psycopg.Error as error:
                # Class name only. Driver messages can include host and SQL.
                emit(event="target unavailable", error=type(error).__name__)
                delay = 1 if time.monotonic() - started > 60 else min(60, delay * 2)
                self.stop.wait(delay)
        emit(event="finished")
        return 0


def main() -> int:
    if os.environ.get("DIP_WORKLOAD_ENABLED") != "1":
        emit(event="disabled")
        return 0
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        # Event.set from a handler can deadlock with Event.wait in this thread.
        signal.signal(sig, lambda *_: Thread(target=stop.set).start())
    try:
        config = configure(os.environ)
        with TemporaryDirectory() as tmp:
            ca = Path(tmp, "target.crt")
            ca.write_text(config.ca)
            return Runner(config, str(ca), stop).run()
    except (Halt, ValueError) as error:
        emit(event="refused", reason=str(error))
        return 2
    except Exception as error:  # noqa: BLE001 - keep driver text out of the logs
        emit(event="failed", error=type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
