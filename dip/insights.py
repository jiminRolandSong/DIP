"""Read-only query rankings and immutable diagnostic evidence."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime

from dip import schemas
from dip.analysis import BASE, CURRENT, STEP, compare, problem, summarize
from dip.collector import slot_for
from dip.evaluations import frames
from dip.repository import (
    assessment,
    evidence,
    finding,
    group_point,
    query_group,
    sample,
    target,
)

router = APIRouter(prefix="/api/v1")


def error(status: int, code: str) -> HTTPException:
    return HTTPException(status, {"code": code, "request_id": str(uuid4())})


def connection(request: Request) -> Iterator[sa.Connection]:
    try:
        with request.app.state.store.connect() as conn:
            yield conn.execution_options(
                isolation_level="REPEATABLE READ",
                dip_alias=getattr(request.app.state, "alias", "primary"),
            )
    except sa.exc.SQLAlchemyError:
        raise error(503, "repository") from None


DB = Annotated[sa.Connection, Depends(connection)]


@dataclass
class Range:
    start: datetime
    end: datetime
    offset: int
    limit: int
    path: str

    def page(self, items: list, more: bool, **coverage) -> dict:
        raw = f"{self.path}|{self.start.isoformat()}|{self.end.isoformat()}|{self.offset + self.limit}"
        return dict(
            start=self.start,
            end=self.end,
            items=items,
            next_cursor=urlsafe_b64encode(raw.encode()).decode() if more else None,
            **coverage,
        )


def bounds(
    request: Request,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: int = Query(50, ge=1, le=100),
    cursor: str | None = Query(None, max_length=256),
) -> Range:
    try:
        offset = 0
        now = datetime.now(UTC)
        if cursor is not None:
            path, a, b, n = urlsafe_b64decode(cursor).decode().split("|")
            if start or end or path != request.url.path:
                raise ValueError
            start, end, offset = (
                datetime.fromisoformat(a),
                datetime.fromisoformat(b),
                int(n),
            )
            if not start.tzinfo or not end.tzinfo or not 0 <= offset <= 100000:
                raise ValueError
        end = (end or now).astimezone(UTC)
        start = (start or end - timedelta(hours=1)).astimezone(UTC)
        if not start < end <= now or end - start > timedelta(days=1) or start.year == 1:
            raise ValueError
        return Range(start, end, offset, limit, request.url.path)
    except (ValueError, OverflowError):
        raise error(422, "invalid_range") from None


Window = Annotated[Range, Depends(bounds)]


def primary(conn: sa.Connection) -> UUID | None:
    return conn.scalar(
        sa.select(target.c.id).where(
            target.c.alias == conn.get_execution_options().get("dip_alias", "primary")
        )
    )


@router.get("/queries", response_model=schemas.Rankings)
def queries(conn: DB, w: Window) -> dict:
    start, end = slot_for(w.start), slot_for(w.end)
    rows = frames(conn, primary(conn), start - BASE, end)
    current = [r for r in rows if r.time >= start]
    baseline = [r for r in rows if r.time <= start]
    issue = problem(current, start, end)
    base_issue = problem(baseline, start - BASE, start)
    items = []
    excluded = 0
    if not issue:
        candidates = set(current[0].groups)
        seen = set()
        for frame in current:
            seen.update(frame.groups)
            candidates.intersection_update(frame.groups)
        excluded = len(seen) - len(candidates)
        for gid in candidates:
            summary = summarize(current, gid)
            if not summary:
                excluded += 1
                continue
            base = None if base_issue else summarize(baseline, gid)
            items.append(
                dict(
                    group_id=gid,
                    **vars(summary),
                    comparison=compare(base, summary) if base else None,
                    baseline_reason=None if base else base_issue or "missing_or_reset",
                )
            )
    items.sort(key=lambda x: (-x["execution_ms"], x["group_id"]))
    stop = w.offset + w.limit
    return w.page(
        items[w.offset : stop],
        len(items) > stop,
        expected_intervals=(end - start) // STEP,
        observed_slots=len(current),
        coverage="tracked_groups",
        reason=issue,
        excluded_groups=excluded,
    )


@router.get("/queries/{group_id}", response_model=schemas.Timeline)
def timeline(group_id: UUID, conn: DB, w: Window) -> dict:
    tid = primary(conn)
    if not conn.scalar(
        sa.select(query_group.c.id).where(
            query_group.c.id == group_id, query_group.c.target_id == tid
        )
    ):
        raise error(404, "unknown_group")
    start, end = slot_for(w.start), slot_for(w.end)
    after = start + w.offset * STEP
    count = min(w.limit, max(0, (end - after) // STEP))
    rows = {r.time: r for r in frames(conn, tid, after, after + count * STEP, group_id)}
    items = []
    for i in range(count):
        a = after + i * STEP
        b = a + STEP
        pair = [rows[k] for k in (a, b) if k in rows]
        reason = problem(pair, a, b)
        value = None if reason else summarize(pair, group_id)
        point = rows[b].groups.get(group_id) if b in rows else None
        items.append(
            {
                "slot_utc": b,
                "sample_id": rows[b].id if b in rows else None,
                "interval": value,
                "reason": None if value else reason or "missing_or_reset",
                "lock_wait_count": point.waits if point else None,
            }
        )
    return w.page(
        items, after + count * STEP < end, expected_intervals=(end - start) // STEP
    )


@router.get("/findings", response_model=schemas.Reports)
def findings(conn: DB, w: Window) -> dict:
    a, f = assessment.c, finding.c
    rows = (
        conn.execute(
            sa.select(assessment)
            .join(sample, sample.c.id == a.end_sample_id)
            .where(
                sample.c.target_id == primary(conn),
                a.end_at > w.start,
                a.end_at <= w.end,
            )
            .order_by(a.end_at.desc(), a.id)
            .offset(w.offset)
            .limit(w.limit + 1)
        )
        .mappings()
        .all()
    )
    items = {r.id: dict(r, findings=[]) for r in rows[: w.limit]}
    if items:
        for hit in conn.execute(
            sa.select(f.id, f.assessment_id, f.group_id, f.rule_code)
            .where(f.assessment_id.in_(items.keys()))
            .order_by(f.id)
        ).mappings():
            items[hit.assessment_id]["findings"].append(dict(hit))
    return w.page(list(items.values()), len(rows) > w.limit)


@router.get("/findings/{finding_id}", response_model=schemas.Detail)
def detail(finding_id: UUID, conn: DB) -> dict:
    a, f, e, s, p = assessment.c, finding.c, evidence.c, sample.c, group_point.c
    row = (
        conn.execute(
            sa.select(finding, a.start_at, a.end_at, a.rule_version)
            .join(assessment, a.id == f.assessment_id)
            .join(sample, s.id == a.end_sample_id)
            .where(f.id == finding_id, s.target_id == primary(conn))
        )
        .mappings()
        .first()
    )
    if not row:
        raise error(404, "unknown_finding")
    refs = conn.execute(
        sa.select(
            e.sample_id,
            e.metric,
            e.window,
            s.slot_utc,
            (s.tick - sa.func.min(s.tick).over()).label("elapsed_seconds"),
            p.calls,
            p.total_exec_ms,
            p.lock_wait_count,
        )
        .select_from(
            evidence.join(sample, s.id == e.sample_id).join(
                group_point,
                sa.and_(p.sample_id == e.sample_id, p.group_id == e.group_id),
            )
        )
        .where(e.finding_id == finding_id)
        .order_by(s.slot_utc)
    ).mappings()
    return dict(
        row, current_start=row.end_at - CURRENT, evidence=[dict(r) for r in refs]
    )
