"""Measure actual Collector cycles including transaction commits and analysis."""

import time
from datetime import UTC, datetime

import sqlalchemy as sa

from dip.adapters.postgres import Postgres
from dip.analysis import THRESHOLDS
from dip.collector import LOCK, Collector, slot_for
from dip.repository import repository

from .common import cli, connect, emit, endpoint, origin, wait


def run(mode: str, when: str) -> None:
    start = origin(int(when))
    for role in ("runtime", "observer"):
        with connect(role) as db:
            emit(role=role, version=db.info.server_version)
    adapter = Postgres(endpoint("observer"))
    engine = repository(endpoint("runtime"))
    collector = Collector(adapter, engine)
    emit(settings=THRESHOLDS, cadence=15, scope=adapter.probe().scope)
    try:
        with engine.connect() as conn:
            if not conn.scalar(
                sa.text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}
            ):
                raise RuntimeError("collector overlap")
            conn.commit()
            indices = range(40) if mode == "throughput" else range(4, 37)
            for i in indices:
                wait(start + 15 * i)
                tick = time.monotonic()
                slot = slot_for(datetime.now(UTC))
                collector.cycle(conn, slot)
                emit(
                    slot=slot.isoformat(),
                    wall_ms=(time.monotonic() - tick) * 1000,
                    late_ms=(tick - start - 15 * i) * 1000,
                    errors=collector.failures,
                )
    finally:
        engine.dispose()
        adapter.close()


if __name__ == "__main__":
    cli(run)
