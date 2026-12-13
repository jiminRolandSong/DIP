from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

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
    scope: Literal["database", "observer"]
    transactions: Status
    activity: Status
    statements: Status
    wait_attribution: Status


class ProbeError(Exception):
    def __init__(self, reason: Status):
        self.reason = reason
        super().__init__(reason)


class Adapter(Protocol):
    def probe(self) -> Capabilities: ...
    def close(self) -> None: ...
