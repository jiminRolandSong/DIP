from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from dip.telemetry import DatabaseHealth, Sessions

Status = Literal[
    "available",
    "absent",
    "restricted",
    "unsupported",
    "timeout",
    "unavailable",
    "denied",
]


class Capabilities(BaseModel):
    model_config = ConfigDict(frozen=True)
    engine: str
    version: int
    source_id: str
    scope: Literal["database", "observer", "server"]
    transactions: Status
    activity: Status
    statements: Status
    wait_attribution: Status


class ProbeError(Exception):
    def __init__(self, reason: Status, *, grants: tuple[str, ...] = ()):
        self.reason = reason
        self.grants = grants  # Fixed codes for local output. Never sent.
        super().__init__(reason)


@dataclass(frozen=True)
class Group:
    key: str
    calls: int
    execution_ms: float
    lock_waits: int | None


@dataclass(frozen=True)
class Snapshot:
    target_time: datetime
    restart: datetime
    reset: datetime | None
    commits: int
    rollbacks: int
    active: int | None
    waits: int | None
    activity: Status
    statements: Status
    groups: tuple[Group, ...] = ()
    eviction_count: int | None = None
    statement_reset: datetime | None = None
    truncated: bool = False
    wait_events: tuple[int, int, int] | None = None  # IO, LWLock, other non-lock
    health: "DatabaseHealth | None" = None
    sessions: "Sessions | str | None" = None


class Adapter(Protocol):
    def collect(self, deadline: float, capabilities: Capabilities) -> Snapshot: ...
    def probe(self) -> Capabilities: ...
    def close(self) -> None: ...
