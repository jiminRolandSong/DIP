"""Accept only bounded synthetic plan measurements, never arbitrary plan text."""

from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Measurement(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    access: Literal["ALL", "ref", "range", "index", "const"]
    rows: int = Field(ge=0)
    cost: float = Field(ge=0)
    median_ms: float = Field(ge=0)


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measured_at: AwareDatetime
    before: Measurement
    after: Measurement


def comparison() -> Comparison:
    try:
        with Path("/reports/plan.json").open("rb") as file:
            return Comparison.model_validate_json(file.read(4097))
    except (OSError, ValueError):
        raise HTTPException(404, "No validated lab result") from None
