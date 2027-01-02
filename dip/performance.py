"""Compare one installation revision using the existing DIP query rules."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from dip.analysis import (
    BASE,
    CURRENT,
    STEP,
    VERSION,
    Frame,
    Point,
    assess,
    compare,
    summarize,
)

WINDOW = int((BASE + CURRENT).total_seconds())
SPLIT = BASE // STEP


def marker(us: int | None) -> datetime | None:
    if us is None or not 0 < us < 4102444800000000:
        return None
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=us)


def frames(rows: list[dict]) -> list[Frame]:
    result = []
    for index, row in enumerate(rows):
        p = row["payload"]
        q = p.get("queries") or {}
        groups = {
            UUID(g["group"]): Point(g["calls"], g["execution_us"] / 1000, g["locks"])
            for g in q.get("groups", [])
        }
        skew = p["target_time"] is None or abs(p["observed"] - p["target_time"]) > 5
        if result and row["slot"] - rows[index - 1]["slot"] == 15:
            skew |= not 10 <= p["tick"] - result[-1].tick <= 20
        result.append(
            Frame(
                UUID(p["event_id"]),
                datetime.fromtimestamp(row["slot"], UTC),
                p["tick"],
                UUID(p["epoch"]),
                marker(p["restart"]),
                marker(q.get("reset_us")),
                q.get("evictions"),
                {
                    "statements": q.get("status", "unsupported")
                    if p["status"] == "available"
                    else p["status"],
                    "scope": (p["engine"], p["scope"], p["reset"]),
                    "truncated": q.get("truncated"),
                    "clock_skew": skew,
                    "wait_attribution": "available"
                    if p["activity"] == "available"
                    else "unsupported",
                },
                groups,
            )
        )
    return result


def visibility(rows: list[dict]) -> str | None:
    """Why query groups are missing or partial in the newest sample."""
    if not rows:
        return None
    p = rows[-1]["payload"]
    if p["status"] != "available":
        return p["status"]
    q = p.get("queries")
    if not q:
        return None
    if q["status"] != "available":
        return q["status"]
    if not q["groups"]:
        return "empty"
    return "partial" if q["truncated"] else "complete"


def analyze(rows: list[dict], end: int, stale: bool = False) -> dict:
    points = frames(rows)
    status, hits = assess(points, datetime.fromtimestamp(end, UTC))
    if stale:
        status, hits = {"status": "insufficient", "reason": "stale"}, {}
    ranking = []
    if status.get("eligible"):
        for gid in points[-1].groups:
            if str(gid) in status["excluded"]:
                continue
            base = summarize(points[: SPLIT + 1], gid)
            current = summarize(points[SPLIT:], gid)
            assert base and current
            ranking.append(
                {
                    "group": str(gid),
                    **compare(base, current),
                    "signals": [code for group, code in hits if group == gid],
                }
            )
        ranking.sort(key=lambda r: (-r["current"]["execution_ms_per_s"], r["group"]))
    latest = rows[-1]["payload"] if rows else {}
    return {
        "version": VERSION,
        "assessment": status,
        "visibility": visibility(rows),
        "engine": latest.get("engine"),
        "scope": latest.get("scope"),
        "end": end,
        "start": end - WINDOW,
        "split": end - int(CURRENT.total_seconds()),
        "ranking": ranking,
        "findings": [
            {"group": str(group), "code": code, **hit}
            for (group, code), hit in hits.items()
        ],
        "evidence": [
            {
                "slot": r["slot"],
                "id": r["payload"]["event_id"],
                "locks": r["payload"]["waits"],
                "events": r["payload"].get("wait_events"),
            }
            for r in rows
        ],
    }
