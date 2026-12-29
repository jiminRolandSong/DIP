"""Bounded SQLite queue. A directory belongs to a single installation credential."""

import os
import sqlite3
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from random import uniform
from threading import RLock

from dip.telemetry import Sample


class Spool:
    def __init__(self, directory: Path, token: str):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "nt":
            from dip.windows import check_directory

            check_directory(directory)
        elif (
            directory.is_symlink()
            or directory.stat().st_uid != os.getuid()
            or directory.stat().st_mode & 0o077
        ):
            raise ValueError("Agent spool requires a private directory")
        path = directory / "queue.sqlite"
        if path.is_symlink():
            raise ValueError("Invalid queue")
        self.lock = RLock()
        self.db = sqlite3.connect(path, timeout=1, check_same_thread=False)
        self.db.executescript("""
          PRAGMA synchronous=FULL;
          PRAGMA secure_delete=ON;
          PRAGMA max_page_count=2048;
          CREATE TABLE IF NOT EXISTS owner (digest TEXT PRIMARY KEY,dropped INTEGER);
          CREATE TABLE IF NOT EXISTS packet (id TEXT PRIMARY KEY,stamp INTEGER,body TEXT,attempt INTEGER DEFAULT 0,due REAL DEFAULT 0);
        """)
        digest = sha256(token.encode()).hexdigest()
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not self.db.execute(
                "SELECT 1 FROM owner WHERE digest=?", (digest,)
            ).fetchone():
                self.db.execute("DELETE FROM packet")
                self.db.execute("DELETE FROM owner")
                self.db.execute("INSERT INTO owner VALUES (?,0)", (digest,))
        self.digest = digest

    def check(self) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        if not self.db.execute(
            "SELECT 1 FROM owner WHERE digest=?", (self.digest,)
        ).fetchone():
            raise RuntimeError("Agent credential changed")

    def prune(self, now: int) -> None:
        n = self.db.execute(
            """DELETE FROM packet WHERE stamp < ? OR id IN
          (SELECT id FROM packet ORDER BY stamp DESC LIMIT -1 OFFSET 240)""",
            (now - 3600,),
        ).rowcount
        self.db.execute("UPDATE owner SET dropped=dropped+?", (n,))

    def put(self, point: Sample) -> None:
        with self.lock, self.db:
            self.check()
            self.db.execute(
                "INSERT INTO packet(id,stamp,body) VALUES (?,?,?)",
                (str(point.event_id), point.observed, point.model_dump_json()),
            )
            self.prune(int(time.time()))

    def stats(self) -> tuple[int, int, int]:
        with self.lock, self.db:
            self.check()
            now = int(time.time())
            self.prune(now)
            count, oldest = self.db.execute(
                "SELECT count(*),min(stamp) FROM packet"
            ).fetchone()
            return (
                count,
                max(0, now - (oldest or now)),
                self.db.execute("SELECT dropped FROM owner").fetchone()[0],
            )

    def drain(self, send: Callable[[Sample], int]) -> None:
        for _ in range(8):
            with self.lock, self.db:
                self.check()
                row = self.db.execute(
                    "SELECT id,body,attempt FROM packet WHERE due<=? ORDER BY stamp DESC LIMIT 1",
                    (time.time(),),
                ).fetchone()
            if not row:
                return
            key, body, attempt = row
            status = send(Sample.model_validate_json(body))
            if status in (401, 403):
                return
            with self.lock, self.db:
                self.check()
                if status in (200, 201):
                    self.db.execute("DELETE FROM packet WHERE id=?", (key,))
                elif 400 <= status < 500 and status not in (408, 428, 429):
                    self.db.execute("DELETE FROM packet WHERE id=?", (key,))
                    self.db.execute("UPDATE owner SET dropped=dropped+1")
                else:
                    delay = uniform(0.5, 1) * min(300, 2 ** min(attempt + 1, 9))
                    self.db.execute(
                        "UPDATE packet SET attempt=attempt+1,due=? WHERE id=?",
                        (time.time() + delay, key),
                    )
                    return
