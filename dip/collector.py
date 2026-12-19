"""One dedicated PostgreSQL session owns sampling and the writes it authorizes."""

import logging
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from time import monotonic
from uuid import UUID, uuid4, uuid5

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from dip.adapters.base import Adapter, Capabilities, ProbeError, Snapshot
from dip.evaluations import checkpoint
from dip.repository import (
    assessment,
    database_point,
    group_point,
    query_group,
    sample,
    target,
)

CADENCE = 15
LOCK = 137022
log = logging.getLogger(__name__)


def slot_for(now: datetime) -> datetime:
    return now.replace(second=now.second // CADENCE * CADENCE, microsecond=0)


def prune(conn: sa.Connection, now: datetime) -> int:
    oldest = (
        sa.select(assessment.c.id)
        .where(assessment.c.start_at < now - timedelta(days=7))
        .order_by(assessment.c.end_at)
        .limit(1000)
    )
    if (
        conn.execute(assessment.delete().where(assessment.c.id.in_(oldest))).rowcount
        == 1000
    ):
        # Finish expiring dependent reports before deleting any referenced slots.
        return 1000
    expired = (
        sa.select(sample.c.id)
        .where(sample.c.slot_utc < now - timedelta(days=7))
        .order_by(sample.c.slot_utc)
        .limit(1000)
    )
    count = conn.execute(sample.delete().where(sample.c.id.in_(expired))).rowcount
    orphan = (
        sa.select(query_group.c.id)
        .where(~sa.exists().where(group_point.c.group_id == query_group.c.id))
        .limit(1000)
    )
    removed = conn.execute(
        query_group.delete().where(query_group.c.id.in_(orphan))
    ).rowcount
    return max(count, removed)


def register(conn: sa.Connection, caps: Capabilities, alias: str = "primary") -> sa.Row:
    row = conn.execute(sa.select(target).where(target.c.alias == alias)).first()
    details = caps.model_dump()
    if row is None:
        return conn.execute(
            target.insert()
            .values(
                id=uuid4(),
                alias=alias,
                engine=caps.engine,
                generation=uuid4(),
                capabilities=details,
            )
            .returning(*target.c)
        ).one()
    if row.engine != caps.engine or row.capabilities["source_id"] != caps.source_id:
        raise ProbeError("unsupported")
    if row.capabilities != details:
        conn.execute(
            target.update().where(target.c.id == row.id).values(capabilities=details)
        )
    return row


def persist(
    conn: sa.Connection,
    registration: sa.Row,
    slot: datetime,
    epoch: UUID,
    started: float,
    caps: Capabilities | None,
    point: Snapshot | None,
    status: str,
) -> None:
    now = datetime.now(UTC)
    quality = {"transactions": status}
    if point and caps:
        quality.update(
            activity=point.activity,
            statements=point.statements,
            scope=caps.scope,
            wait_attribution=caps.wait_attribution
            if point.activity == "available"
            else point.activity,
            truncated=point.truncated,
            clock_skew=abs((point.target_time - now).total_seconds()) > 5,
        )
    sid = uuid4()
    conn.execute(
        sample.insert().values(
            id=sid,
            target_id=registration.id,
            slot_utc=slot,
            captured_at=now,
            epoch=epoch,
            tick=started,
            elapsed_ms=(monotonic() - started) * 1000,
            quality=quality,
            target_time=point.target_time if point else None,
            restart=point.restart if point else None,
            eviction_count=point.eviction_count if point else None,
            statement_reset=point.statement_reset if point else None,
            analysis_state="pending" if not slot.second else "skipped",
        )
    )
    if not point:
        return
    conn.execute(
        database_point.insert().values(
            sample_id=sid,
            commits=point.commits,
            rollbacks=point.rollbacks,
            reset_at=point.reset,
            active_count=point.active,
            lock_wait_count=point.waits,
        )
    )
    if point.groups:
        keys = []
        points = []
        for g in point.groups:
            gid = uuid5(registration.generation, g.key)
            keys.append(
                {
                    "id": gid,
                    "target_id": registration.id,
                    "generation": registration.generation,
                    "engine_key": g.key,
                }
            )
            points.append(
                {
                    "sample_id": sid,
                    "group_id": gid,
                    "calls": g.calls,
                    "total_exec_ms": g.execution_ms,
                    "lock_wait_count": g.lock_waits,
                }
            )
        conn.execute(insert(query_group).on_conflict_do_nothing(), keys)
        conn.execute(group_point.insert(), points)


class Collector:
    def __init__(self, adapter: Adapter, store: sa.Engine, alias: str = "primary"):
        self.alias = alias
        self.adapter = adapter
        self.store = store
        self.epoch = uuid4()
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True, name="dip-collector")
        self.last_commit: tuple[float, float] | None = None
        self.failures = 0
        self.last_error = None
        self.cleanup_due = 0.0
        self.last_cleanup: datetime | None = None
        self.retry_at = 0.0
        self.attempts = 0

    def cycle(self, conn: sa.Connection, slot: datetime) -> None:
        started = monotonic()
        # Retry on regular ticks after 1, 2 or 4 slots. Allow scheduling jitter.
        if started < self.retry_at:
            return
        with conn.begin():
            registration = conn.execute(
                sa.select(target).where(target.c.alias == self.alias)
            ).first()
            if registration:
                latest = conn.scalar(
                    sa.select(sa.func.max(sample.c.slot_utc)).where(
                        sample.c.target_id == registration.id
                    )
                )
                if latest and slot <= latest:
                    return
            point = caps = None
            status = "available"
            try:
                caps = self.adapter.probe()
                registration = register(conn, caps, self.alias)
                point = self.adapter.collect(started + 10, caps)
                if monotonic() - started >= 10:
                    raise ProbeError("timeout")
                self.attempts = 0
            except ProbeError as error:
                point = None
                status = error.reason
                self.attempts = min(3, self.attempts + 1)
                self.retry_at = started + CADENCE * (2 ** (self.attempts - 1) - 0.5)
                self.failure(status)
            writing = registration is not None and not self.stop.is_set()
            if writing:
                persist(
                    conn, registration, slot, self.epoch, started, caps, point, status
                )
        # Publish the pair atomically only after the transaction commits.
        if writing and point is not None:
            committed = monotonic()
            self.last_commit = (committed, committed - started)
        if registration and not self.stop.is_set():
            # Drain a bounded backlog without coupling the poll commit to analysis.
            for _ in range(4):
                with conn.begin():
                    if (
                        not checkpoint(conn, registration.id)
                        or monotonic() - started > 11
                    ):
                        break
        if self.alias == "primary" and monotonic() >= self.cleanup_due:
            with conn.begin():
                count = prune(conn, datetime.now(UTC))
            self.last_cleanup = datetime.now(UTC)
            self.cleanup_due = monotonic() + (CADENCE if count == 1000 else 3600)

    def failure(self, reason: str) -> None:
        self.failures += 1
        self.last_error = {"reason": reason, "at": datetime.now(UTC)}
        log.warning("collection failed: %s", reason)

    def run(self) -> None:
        due = monotonic()
        while not self.stop.is_set():
            try:
                with self.store.connect() as conn:
                    try:
                        owner = conn.scalar(
                            sa.text("SELECT pg_try_advisory_lock(:key)"),
                            {"key": LOCK + int(self.alias == "mysql")},
                        )
                        conn.commit()
                        while owner and not self.stop.is_set():
                            self.cycle(conn, slot_for(datetime.now(UTC)))
                            due += CADENCE
                            while due <= monotonic():
                                due += CADENCE
                            self.stop.wait(due - monotonic())
                    finally:
                        # Never return a session holding a lock to the pool.
                        conn.invalidate()
            except sa.exc.SQLAlchemyError:
                self.failure("repository")
            except Exception:  # noqa: BLE001 - isolate worker failures without exposing SQL
                self.failure("internal")
            self.stop.wait(2)
            due = monotonic()
