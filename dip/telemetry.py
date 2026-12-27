"""Wire v2. No connection strings, SQL, raw identifiers or free-form errors."""

from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

HEARTBEAT = "/api/v2/agent/heartbeat"
SAMPLES = "/api/v2/agent/samples"
Count = Annotated[int, Field(ge=0, le=2**63 - 1)]
Result = Literal[
    "available",
    "timeout",
    "denied",
    "unsupported",
    "unavailable",
    "restricted",
    "absent",
]


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    version: Literal[2]
    engine: Literal["postgresql", "mysql"]
    event_id: UUID
    epoch: UUID
    sequence: Count
    observed: Annotated[int, Field(ge=1, le=4102444800)]


class Heartbeat(Event):
    poll: Count
    status: Result | Literal["starting"]
    queued: Annotated[int, Field(ge=0, le=240)]
    oldest_seconds: Count
    dropped: Count
    storage_error: bool


class WaitEvents(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    io: Count
    lwlock: Count
    other: Count


class QueryPoint(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    group: UUID
    calls: Count
    execution_us: Count
    locks: Count | None


class Queries(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    status: Result
    reset_us: Count | None
    evictions: Count | None
    truncated: bool
    groups: Annotated[tuple[QueryPoint, ...], Field(max_length=100)]


class DatabaseHealth(BaseModel):
    """PostgreSQL database totals and the server-wide connection setting."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    connections: Count
    max_connections: Annotated[int, Field(ge=1, le=2**31 - 1)]
    hits: Count
    reads: Count
    deadlocks: Count
    temp_files: Count
    temp_bytes: Count
    size_bytes: Count | None = Field(default=None, exclude_if=lambda v: v is None)
    size_error: Literal["denied", "timeout", "unavailable", "unsupported"] | None = (
        Field(default=None, exclude_if=lambda v: v is None)
    )

    @model_validator(mode="after")
    def size_result(self):
        if self.size_bytes is not None and self.size_error:
            raise ValueError("conflicting size result")
        return self


LONG_SECONDS = 60
SessionFailure = Literal[
    "denied", "timeout", "restricted", "unsupported", "unavailable"
]
Ordinal = Annotated[int, Field(ge=1, le=2**31 - 1)]


class BlockingLink(BaseModel):
    """Ordinals are local to one sample. A missing wait start is unknown."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    blocker: Ordinal
    waiter: Ordinal
    wait_ms: Count | None
    idle_transaction: bool
    transaction_s: Count | None


class Sessions(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    visibility: Literal["database", "visible"]
    running: Count
    idle: Count
    idle_tx: Count
    other: Count
    long_queries: Count
    long_transactions: Count
    oldest_query_s: Count | None
    oldest_transaction_s: Count | None
    lock_waiters: Count
    links: Annotated[tuple[BlockingLink, ...], Field(max_length=16)] = Field(
        default=(), exclude_if=lambda v: not v
    )
    partial: bool = Field(default=False, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def consistent(self):
        total = self.running + self.idle + self.idle_tx + self.other
        if (
            self.long_queries > self.running
            or self.long_transactions > total
            or self.lock_waiters > total
            or bool(self.long_queries) != ((self.oldest_query_s or 0) >= LONG_SECONDS)
            or bool(self.long_transactions)
            != ((self.oldest_transaction_s or 0) >= LONG_SECONDS)
            or (not self.running and self.oldest_query_s is not None)
        ):
            raise ValueError("inconsistent session counts")
        pairs = {(edge.blocker, edge.waiter) for edge in self.links}
        waiters = {edge.waiter for edge in self.links}
        if (
            len(pairs) != len(self.links)
            or any(a == b or max(a, b) > total for a, b in pairs)
            or len(waiters) > min(8, self.lock_waiters)
            or (not self.partial and len(waiters) != self.lock_waiters)
        ):
            raise ValueError("inconsistent lock graph")
        return self


class Sample(Event):
    sessions: Sessions | SessionFailure | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    health: DatabaseHealth | None = Field(default=None, exclude_if=lambda v: v is None)
    queries: Queries | None = Field(default=None, exclude_if=lambda v: v is None)
    wait_events: WaitEvents | None = Field(default=None, exclude_if=lambda v: v is None)
    status: Result
    tick: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    commits: Count | None = None
    rollbacks: Count | None = None
    restart: int | None = None
    reset: int | None = None
    scope: Literal["database", "observer", "server"] | None = None
    target_time: int | None = None
    activity: Result | None = None
    active: Count | None = None
    waits: Count | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.sessions is not None and (
            self.engine != "postgresql" or self.status != "available"
        ):
            raise ValueError("unexpected session data")
        if (
            isinstance(self.sessions, Sessions)
            and self.sessions.visibility == "database"
            and self.scope != "database"
        ):
            raise ValueError("invalid session scope")
        if self.health and (self.engine != "postgresql" or self.status != "available"):
            raise ValueError("unexpected PostgreSQL counters")
        if q := self.queries:
            if (
                self.status != "available"
                or (q.status != "available" and q.groups)
                or len({g.group for g in q.groups}) != len(q.groups)
            ):
                raise ValueError("invalid statement sample")
            attributed = [g.locks for g in q.groups if g.locks is not None]
            if attributed and (
                len(attributed) != len(q.groups)
                or self.waits is None
                or sum(attributed) > self.waits
            ):
                raise ValueError("invalid lock attribution")
        required = (
            self.commits,
            self.rollbacks,
            self.scope,
            self.restart,
            self.target_time,
            self.activity,
        )
        if self.status == "available":
            if None in required or not isfinite(self.tick):
                raise ValueError("incomplete")
            if (self.engine == "mysql") != (self.scope == "server") or (
                self.engine == "mysql" and self.activity != "unsupported"
            ):
                raise ValueError("invalid engine scope")
            if self.activity == "available":
                if (
                    self.active is None
                    or self.waits is None
                    or self.waits
                    + (
                        sum(self.wait_events.model_dump().values())
                        if self.wait_events
                        else 0
                    )
                    > self.active
                ):
                    raise ValueError("invalid activity")
            elif self.wait_events or self.active is not None or self.waits is not None:
                raise ValueError("restricted")
        elif any(
            v is not None
            for v in (*required, self.wait_events, self.reset, self.active, self.waits)
        ):
            raise ValueError("failed poll")
        return self


def history(rows: list[dict]) -> list[dict]:
    """Only comparable adjacent observations can produce a rate."""
    previous = None
    for row in rows:
        point = row["payload"]
        reason = None
        if point["status"] != "available":
            reason = point["status"]
        elif not previous or previous["status"] != "available":
            reason = "baseline"
        elif point["observed"] // 15 - previous["observed"] // 15 != 1:
            reason = "gap"
        elif any(
            point[k] != previous[k] for k in ("epoch", "restart", "reset", "scope")
        ):
            reason = "discontinuity"
        elif (
            any(abs(p["observed"] - p["target_time"]) > 5 for p in (previous, point))
            or not 10 <= point["tick"] - previous["tick"] <= 20
        ):
            reason = "clock"
        elif any(point[k] < previous[k] for k in ("commits", "rollbacks")):
            reason = "reset"
        row["rate_reason"] = reason
        for k in ("commits", "rollbacks"):
            row[k + "_per_s"] = (
                None
                if reason
                else (point[k] - previous[k]) / (point["tick"] - previous["tick"])
            )
        previous = point
    return rows
