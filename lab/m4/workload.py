"""Fixed lab-only transactions. This container cannot reach the repository."""

import time
from concurrent.futures import ThreadPoolExecutor

from .common import cli, connect, emit, origin, wait

# Model a fixed CPU component in the row update. No sleeps inside the transaction.
UPDATE = """UPDATE synthetic.orders SET digest=md5(repeat(digest,16384)), revisions=revisions+1 WHERE id=%s"""


# Only the paced fixture includes a fixed service delay. This holds the
# per-call cost steady across rates without changing the four-client benchmark.
PACED_UPDATE = UPDATE.replace(" WHERE", " FROM pg_sleep(0.012) WHERE")


def seed() -> None:
    with connect("workload") as c, c.transaction():
        c.execute(
            "ALTER TABLE synthetic.orders ADD COLUMN IF NOT EXISTS digest text, ADD COLUMN IF NOT EXISTS revisions bigint"
        )
        c.execute("TRUNCATE synthetic.orders")
        c.execute(
            """INSERT INTO synthetic.orders SELECT n, md5('42:'||n),0 FROM generate_series(1,100000) n"""
        )
        c.execute("ANALYZE synthetic.orders")
    emit(seed=42, orders=100000)


def worker(start: float, key: int) -> int:
    count = 0
    with connect("workload") as c:
        wait(start)
        while time.monotonic() < start + 600:
            if c.execute(UPDATE, (key,)).rowcount != 1:
                raise RuntimeError("seed")
            count += 1
    return count


def hold(start: float, offset: int, duration: int) -> None:
    with connect("workload", "dip-holder") as c:
        wait(start + offset)
        try:
            c.execute("BEGIN")
            c.execute(
                "SELECT id FROM synthetic.orders WHERE id=1 FOR UPDATE"
            ).fetchone()
            emit(holder="locked", duration=duration)
            time.sleep(duration)
        finally:
            c.execute("ROLLBACK")
            emit(holder="released")


def paced(mode: str, start: float, offset: int, duration: int) -> None:
    with connect("workload") as c, ThreadPoolExecutor(max_workers=1) as pool:
        holder = (
            pool.submit(hold, start + 360, offset, duration) if mode == "lock" else None
        )
        for minute in range(9):
            rate = 6 if mode == "volume" and minute == 6 else 2
            count = 0
            for i in range(60 * rate):
                due = start + 60 * minute + (i + 0.5) / rate
                if time.monotonic() > due:
                    continue
                wait(due)
                if c.execute(PACED_UPDATE, (1,)).rowcount != 1:
                    raise RuntimeError("seed")
                count += 1
            emit(minute=minute, calls=count)
        if holder:
            holder.result()
        wait(start + 540)
        left = c.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE application_name='dip-holder'"
        ).fetchone()[0]
        emit(holders=left)


def main(mode: str, when: str = "0", offset: str = "5", duration: str = "35") -> None:
    if mode == "seed":
        seed()
        return
    start = origin(int(when))
    if mode == "throughput":
        with ThreadPoolExecutor(max_workers=4) as pool:
            counts = list(pool.map(lambda key: worker(start, key), range(1, 5)))
        emit(counts=counts, tps=sum(counts) / 600)
    elif (
        mode in {"control", "volume", "lock"}
        and int(offset) in {5, 12}
        and int(duration) in {5, 15, 35}
    ):
        paced(mode, start, int(offset), int(duration))
    else:
        raise ValueError("scenario")


if __name__ == "__main__":
    cli(main)
