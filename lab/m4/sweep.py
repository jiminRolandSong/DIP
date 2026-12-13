"""Supplementary visibility experiments on a separate synthetic cluster."""

import time
from concurrent.futures import ThreadPoolExecutor

from dip.adapters.postgres import Postgres

from .common import cli, connect, emit, endpoint, origin, wait
from .workload import UPDATE, hold

CASES = [(delay, duration) for duration in (5, 15, 35) for delay in (5, 12)]


def blocking(when: float, delay: int, duration: int) -> None:
    with connect("workload") as worker, ThreadPoolExecutor(max_workers=1) as pool:
        worker.execute(UPDATE, (1,))
        future = pool.submit(hold, when, delay, duration)
        wait(when + delay + 0.25)
        t = time.monotonic()
        worker.execute(UPDATE, (1,))
        elapsed = time.monotonic() - t
        future.result()
        emit(offset=delay, duration=duration, blocked_s=elapsed)
        if abs(elapsed - duration) > 1:
            raise RuntimeError("blocking duration")


def sample(when: float, delay: int, duration: int) -> None:
    with connect("observer"):
        pass
    observer = Postgres(endpoint("observer"))
    caps = observer.probe()
    hits = []
    for second in (15, 30, 45):
        wait(when + second)
        snapshot = observer.collect(time.monotonic() + 10, caps)
        if snapshot.statements != "available" or snapshot.activity != "available":
            raise RuntimeError("visibility")
        if any(group.lock_waits for group in snapshot.groups):
            hits.append(second)
    emit(offset=delay, duration=duration, hit_seconds=hits)


def late_group() -> None:
    with connect("workload") as c:
        # Fixed structural variants prevent constant normalization from merging the groups.
        for width in range(1, 151):
            for _ in range(3):
                c.execute("SELECT pg_sleep(0.010)" + ",1" * width).fetchone()
        stats = """SELECT queryid,calls,total_exec_time FROM public.pg_stat_statements(false)
            WHERE dbid=(SELECT oid FROM pg_database WHERE datname=current_database())
            AND userid=current_user::regrole AND toplevel AND queryid IS NOT NULL
            ORDER BY total_exec_time DESC,queryid"""
        c.execute(stats).fetchall()
        before = {r[0] for r in c.execute(stats)}
        for i in range(2):
            c.execute("SELECT pg_sleep(0.020),true,pg_backend_pid()").fetchone()
            ranked = c.execute(stats).fetchall()
            new = [
                (index, row)
                for index, row in enumerate(ranked, 1)
                if row[0] not in before
            ]
            if len(new) != 1 or len(before) < 150:
                raise RuntimeError("unexpected group count")
            rank, (_, calls, ms) = new[0]
            emit(
                previous=len(before),
                attempt=i + 1,
                rank=rank,
                calls=calls,
                total_ms=ms,
                tracked=rank <= 100,
            )


def run(side: str, when: str) -> None:
    start = origin(int(when))
    action = {"workload": blocking, "observer": sample}[side]
    for i, (delay, duration) in enumerate(CASES):
        wait(start + 60 * i)
        action(start + 60 * i, delay, duration)
    if side == "workload":
        wait(start + 360)
        late_group()


if __name__ == "__main__":
    cli(run)
