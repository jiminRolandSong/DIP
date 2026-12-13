"""Allowlisted, versioned public analysis fields."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from dip.analysis import Summary


class Comparison(BaseModel):
    baseline: Summary
    current: Summary
    rate_ratio: float | None
    mean_ratio: float | None
    change_ms_per_s: float


class Ranked(BaseModel):
    group_id: UUID
    calls: int
    execution_ms: float
    seconds: float
    calls_per_s: float
    mean_ms: float | None
    execution_ms_per_s: float
    lock_samples: int | None
    comparison: Comparison | None
    baseline_reason: str | None


class Interval(BaseModel):
    slot_utc: datetime
    sample_id: UUID | None
    interval: Summary | None
    reason: str | None
    lock_wait_count: int | None


class Page(BaseModel):
    start: datetime
    end: datetime
    next_cursor: str | None


class Rankings(Page):
    items: list[Ranked]
    expected_intervals: int
    observed_slots: int
    excluded_groups: int
    coverage: str
    reason: str | None


class Timeline(Page):
    items: list[Interval]
    expected_intervals: int


class Hit(BaseModel):
    id: UUID
    group_id: UUID
    assessment_id: UUID
    rule_code: Literal["slowdown", "volume", "possible_lock_contention"]


class Result(BaseModel):
    status: Literal["insufficient", "matched", "no_match"]
    reason: str | None
    eligible: int = 0
    excluded: dict[UUID, str] = Field(default_factory=dict)


class Window(BaseModel):
    start_at: datetime
    end_at: datetime
    rule_version: str


class Assessment(Window):
    id: UUID
    end_sample_id: UUID
    result: Result
    findings: list[Hit]


class Reports(Page):
    items: list[Assessment]


class Evidence(BaseModel):
    sample_id: UUID
    metric: str
    window: Literal["baseline", "boundary", "current"]
    slot_utc: datetime
    elapsed_seconds: float
    calls: int
    total_exec_ms: float
    lock_wait_count: int | None


class Explanation(Comparison):
    thresholds: dict[str, float]
    alternative: str
    next_check: str
    caveat: str


class Detail(Hit, Window):
    current_start: datetime
    details: Explanation
    evidence: list[Evidence]
