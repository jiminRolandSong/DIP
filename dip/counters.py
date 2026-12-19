"""Only these integer fields may cross the installation boundary."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Counters(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    slot: int = Field(ge=0, le=2**63 - 1, multiple_of=15)
    commits: int = Field(ge=0, le=2**63 - 1)
    rollbacks: int = Field(ge=0, le=2**63 - 1)


@dataclass(frozen=True)
class Latest:
    installation_id: UUID
    slot: int
    commits: int
    rollbacks: int


PATH = "/api/v1/agent/counters"
