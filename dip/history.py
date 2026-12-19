"""Bounded reads over UTC slots. Never substitute zero for missing evidence."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel

from dip.collector import CADENCE, slot_for
from dip.repository import database_point, sample, target

router = APIRouter()
s = sample.c
d = database_point.c


class Freshness(BaseModel):
    last_success: datetime | None
    lag_seconds: float | None
    stale: bool


class Metric(BaseModel):
    sample_id: UUID
    slot_utc: datetime
    captured_at: datetime
    commits_per_s: float | None
    rollbacks_per_s: float | None
    active_count: int | None
    lock_wait_count: int | None
    rate_reason: str | None
    quality: dict[str, str | bool]


class Page(BaseModel):
    start: datetime
    end: datetime
    expected_slots: int
    available_slots: int
    items: list[Metric]
    next_cursor: str | None


def freshness(
    engine: sa.Engine, now: datetime, alias: str = "primary"
) -> dict[str, Freshness]:
    families = ("transactions", "activity", "statements", "wait_attribution")
    with engine.connect() as conn:
        row = conn.execute(
            sa.select(
                *(
                    sa.func.max(s.captured_at).filter(
                        s.quality[name].astext == "available"
                    )
                    for name in families
                )
            )
            .join(target, target.c.id == s.target_id)
            .where(target.c.alias == alias)
        ).one()
    result = {}
    for name, last in zip(families, row, strict=True):
        lag = (now - last).total_seconds() if last else None
        result[name] = Freshness(
            last_success=last, lag_seconds=lag, stale=lag is None or lag > 30 or lag < 0
        )
    return result


def invalid_reason(previous: sa.Row | None, current: sa.Row) -> str | None:
    if current.commits is None:
        return current.quality["transactions"]
    if previous is None:
        return "first"
    if previous.commits is None or current.slot_utc - previous.slot_utc != timedelta(
        seconds=CADENCE
    ):
        return "gap"
    if current.epoch != previous.epoch or current.restart != previous.restart:
        return "restart"
    if current.quality["scope"] != previous.quality["scope"]:
        return "scope"
    if (
        current.reset_at != previous.reset_at
        or current.commits < previous.commits
        or current.rollbacks < previous.rollbacks
    ):
        return "reset"
    if current.tick <= previous.tick:
        return "clock"
    return None


def metric(previous: sa.Row | None, current: sa.Row) -> Metric:
    reason = invalid_reason(previous, current)
    commits = rollbacks = None
    if reason is None and previous is not None:
        elapsed = current.tick - previous.tick
        commits = (current.commits - previous.commits) / elapsed
        rollbacks = (current.rollbacks - previous.rollbacks) / elapsed
    return Metric(
        sample_id=current.id,
        slot_utc=current.slot_utc,
        captured_at=current.captured_at,
        commits_per_s=commits,
        rollbacks_per_s=rollbacks,
        active_count=current.active_count,
        lock_wait_count=current.lock_wait_count,
        quality=current.quality,
        rate_reason=reason,
    )


def read_page(
    engine: sa.Engine,
    start: datetime,
    end: datetime,
    after: datetime,
    limit: int,
    alias: str = "primary",
) -> Page:
    base = (
        sa.select(
            sample,
            d.commits,
            d.rollbacks,
            d.reset_at,
            d.active_count,
            d.lock_wait_count,
        )
        .outerjoin(database_point, d.sample_id == s.id)
        .join(target, s.target_id == target.c.id)
        .where(target.c.alias == alias)
    )
    with engine.connect() as conn:
        prev = conn.execute(
            base.where(s.slot_utc <= after).order_by(s.slot_utc.desc()).limit(1)
        ).first()
        rows = conn.execute(
            base.where(s.slot_utc > after, s.slot_utc <= end)
            .order_by(s.slot_utc)
            .limit(limit + 1)
        ).all()
        available = conn.scalar(
            sa.select(sa.func.count()).select_from(
                base.where(
                    s.slot_utc > start, s.slot_utc <= end, d.commits.is_not(None)
                ).subquery()
            )
        )
    items = []
    for row in rows[:limit]:
        items.append(metric(prev, row))
        prev = row
    cursor = None
    if len(rows) > limit:
        raw = "|".join(t.isoformat() for t in (start, end, items[-1].slot_utc))
        cursor = urlsafe_b64encode(raw.encode()).decode()
    return Page(
        start=start,
        end=end,
        items=items,
        next_cursor=cursor,
        available_slots=available,
        expected_slots=int((slot_for(end) - slot_for(start)).total_seconds() / CADENCE),
    )


@router.get("/api/v1/metrics")
def metrics(
    request: Request,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: int = Query(50, ge=1, le=100),
    cursor: str | None = Query(None, max_length=256),
) -> Page:
    try:
        if cursor is not None:
            if start or end:
                raise ValueError
            start, end, after = (
                datetime.fromisoformat(t)
                for t in urlsafe_b64decode(cursor).decode().split("|")
            )
            if not all(t.tzinfo for t in (start, end, after)):
                raise ValueError
        else:
            end = end or datetime.now(UTC)
            start = start or end - timedelta(hours=1)
            after = start
        start, end, after = (t.astimezone(UTC) for t in (start, end, after))
        if not start <= after < end or end - start > timedelta(days=1):
            raise ValueError
    except (ValueError, OverflowError):
        raise HTTPException(
            422, {"code": "invalid_range", "request_id": str(uuid4())}
        ) from None
    try:
        return read_page(
            request.app.state.store,
            start,
            end,
            after,
            limit,
            getattr(request.app.state, "alias", "primary"),
        )
    except sa.exc.SQLAlchemyError:
        raise HTTPException(
            503, {"code": "repository", "request_id": str(uuid4())}
        ) from None
