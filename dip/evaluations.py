"""Read normalized snapshots and commit a minute checkpoint in one transaction."""

from datetime import datetime
from uuid import UUID, uuid5

import sqlalchemy as sa

from dip.analysis import BASE, CURRENT, VERSION, Frame, Point, assess
from dip.repository import assessment, evidence, finding, group_point, sample


def frames(
    conn: sa.Connection,
    tid: UUID | None,
    start: datetime,
    end: datetime,
    gid: UUID | None = None,
) -> list[Frame]:
    s, p = sample.c, group_point.c
    # Fetch quality once per slot, even for 100 tracked groups.
    slots = (
        sa.select(
            s.id,
            s.slot_utc,
            s.tick,
            s.epoch,
            s.restart,
            s.statement_reset,
            s.eviction_count,
            s.quality,
        )
        .where(s.target_id == tid, s.slot_utc.between(start, end))
        .order_by(s.slot_utc)
    )
    by_id = {r.id: Frame(*r, {}) for r in conn.execute(slots)}
    if not by_id:
        return []
    points = sa.select(group_point).where(p.sample_id.in_(by_id.keys()))
    if gid is not None:
        points = points.where(p.group_id == gid)
    for sid, group, calls, ms, waits in conn.execute(
        points.execution_options(stream_results=True)
    ):
        by_id[sid].groups[group] = Point(calls, ms, waits)
    result = list(by_id.values())
    return result


def checkpoint(conn: sa.Connection, tid: UUID) -> bool:
    s = sample.c
    row = conn.execute(
        sa.select(s.id, s.slot_utc)
        .where(s.target_id == tid, s.analysis_state == "pending")
        .order_by(s.slot_utc)
        .limit(1)
        .with_for_update()
    ).first()
    if not row:
        return False
    end = row.slot_utc
    start = end - BASE - CURRENT
    rows = frames(conn, tid, start, end)
    result, hits = assess(rows, end)
    aid = uuid5(row.id, VERSION)
    conn.execute(
        assessment.insert().values(
            id=aid,
            end_sample_id=row.id,
            start_at=start,
            end_at=end,
            rule_version=VERSION,
            result=result,
        )
    )
    facts = []
    links = []
    for (gid, code), details in hits.items():
        fid = uuid5(aid, f"{gid}:{code}")
        facts.append(
            {
                "id": fid,
                "assessment_id": aid,
                "group_id": gid,
                "rule_code": code,
                "details": details,
            }
        )
        for frame in rows:
            links.append(
                {
                    "finding_id": fid,
                    "sample_id": frame.id,
                    "group_id": gid,
                    "metric": "group_point",
                    "window": "baseline"
                    if frame.time < end - CURRENT
                    else "boundary"
                    if frame.time == end - CURRENT
                    else "current",
                }
            )
    if facts:
        conn.execute(finding.insert(), facts)
        conn.execute(evidence.insert(), links)
    conn.execute(
        sample.update().where(s.id == row.id).values(analysis_state="complete")
    )
    return True
