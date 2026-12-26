"""Pure analysis of ordered, opaque group observations on the UTC sample grid."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from math import isfinite
from uuid import UUID

STEP = timedelta(seconds=15)
BASE = timedelta(minutes=5)
CURRENT = timedelta(minutes=1)
VERSION = "2"
THRESHOLDS = {
    "min_calls": 20,
    "mean_ratio": 2,
    "rise_ms": 10,
    "rate_ratio": 2,
    "stable_fraction": 0.2,
    "lock_samples": 2,
}


@dataclass(frozen=True, slots=True)
class Point:
    calls: int
    ms: float
    waits: int | None


@dataclass(frozen=True)
class Frame:
    id: UUID
    time: datetime
    tick: float
    epoch: UUID
    restart: datetime | None
    reset: datetime | None
    evictions: int | None
    quality: dict
    groups: dict[UUID, Point]


@dataclass(frozen=True)
class Summary:
    calls: int
    execution_ms: float
    seconds: float
    calls_per_s: float
    mean_ms: float | None
    execution_ms_per_s: float
    lock_samples: int | None


def problem(rows: list[Frame], start: datetime, end: datetime) -> str | None:
    if not rows or rows[0].time != start or rows[-1].time != end or end <= start:
        return "incomplete"
    for i, b in enumerate(rows):
        q = b.quality
        if q.get("statements") != "available":
            return q.get("statements", q.get("transactions", "unavailable"))
        if q.get("truncated"):
            return "truncated"
        if q.get("clock_skew") or not isfinite(b.tick):
            return "clock"
        if b.evictions is None or b.reset is None or b.restart is None:
            return "markers"
        if i:
            a = rows[i - 1]
            if b.time - a.time != STEP:
                return "gap"
            if b.tick <= a.tick:
                return "clock"
            if b.epoch != a.epoch or b.restart != a.restart:
                return "restart"
            if b.quality.get("scope") != a.quality.get("scope"):
                return "scope"
            if b.reset != a.reset or b.evictions != a.evictions:
                return "reset_or_eviction"
    return None


def summarize(rows: list[Frame], gid: UUID) -> Summary | None:
    """Caller checks shared window quality once before comparing groups."""
    points = [r.groups.get(gid) for r in rows]
    if len(points) < 2 or None in points:
        return None
    locks = 0
    unknown = False
    for i, p in enumerate(points):
        if p.calls < 0 or not isfinite(p.ms) or p.ms < 0:
            return None
        if i:
            prev = points[i - 1]
            if p.calls < prev.calls or p.ms < prev.ms:
                return None
            if (
                rows[i].quality.get("wait_attribution") != "available"
                or p.waits is None
            ):
                unknown = True
            elif p.waits > 0:
                locks += 1
    seconds = rows[-1].tick - rows[0].tick
    calls = points[-1].calls - points[0].calls
    ms = points[-1].ms - points[0].ms
    return Summary(
        calls,
        ms,
        seconds,
        calls / seconds,
        ms / calls if calls else None,
        ms / seconds,
        None if unknown else locks,
    )


def compare(base: Summary, current: Summary) -> dict:
    return {
        "baseline": asdict(base),
        "current": asdict(current),
        "rate_ratio": current.calls_per_s / base.calls_per_s
        if base.calls_per_s
        else None,
        "mean_ratio": current.mean_ms / base.mean_ms
        if base.mean_ms and current.mean_ms is not None
        else None,
        "change_ms_per_s": current.execution_ms_per_s - base.execution_ms_per_s,
    }


ADVICE = {
    "slowdown": (
        "Data distribution or I/O may have changed.",
        "Compare input distributions and storage latency.",
    ),
    "volume": (
        "More clients or retries may explain the higher rate.",
        "Check request counts and retry rates.",
    ),
    "possible_lock_contention": (
        "I/O or data skew could also increase latency.",
        "Repeat without the holder and compare the same group.",
    ),
}


def volume_growth(
    baseline: list[Frame], gid: UUID, base: Summary, current: Summary
) -> bool:
    """Exclude leading flat intervals only. Caller validated positive calls."""
    start = baseline[0].groups[gid].calls
    for left, right in pairwise(baseline):
        if right.groups[gid].calls > start:
            # A single partial interval after inactivity can exaggerate growth.
            # Require at least one comparison window of post-idle history.
            if baseline[-1].time - left.time < CURRENT:
                return False
            rate = base.calls / (baseline[-1].tick - left.tick)
            return current.calls_per_s >= THRESHOLDS["rate_ratio"] * rate
    raise ValueError("Expected calls in the baseline")


def assess(rows: list[Frame], end: datetime) -> tuple[dict, dict]:
    split = end - CURRENT
    reason = problem(rows, split - BASE, end)
    if reason:
        return {"status": "insufficient", "reason": reason}, {}
    excluded = {}
    findings = {}
    eligible = 0
    t = THRESHOLDS
    intervals = CURRENT // STEP
    baseline = rows[:-intervals]
    for gid in sorted(set().union(*(r.groups for r in rows))):
        base = summarize(baseline, gid)
        cur = summarize(rows[-intervals - 1 :], gid)
        if not base or not cur:
            excluded[str(gid)] = "missing_or_reset"
            continue
        if min(base.calls, cur.calls) < t["min_calls"] or not base.mean_ms:
            excluded[str(gid)] = "insufficient_calls_or_baseline"
            continue
        eligible += 1
        values = compare(base, cur)
        rules = []
        if (
            values["mean_ratio"] >= t["mean_ratio"]
            and cur.mean_ms - base.mean_ms >= t["rise_ms"]
        ):
            rules.append("slowdown")
            if cur.lock_samples is not None and cur.lock_samples >= t["lock_samples"]:
                rules.append("possible_lock_contention")
        elif (
            values["rate_ratio"] >= t["rate_ratio"]
            and volume_growth(baseline, gid, base, cur)
            and 1 - t["stable_fraction"]
            <= values["mean_ratio"]
            <= 1 + t["stable_fraction"]
        ):
            rules.append("volume")
        for code in rules:
            alternative, check = ADVICE[code]
            findings[gid, code] = dict(
                **values,
                thresholds=t,
                alternative=alternative,
                next_check=check,
                caveat="Sampled waits do not establish a blocker. Selective resets and query ID collisions may escape detection.",
            )
    status = "matched" if findings else "no_match" if eligible else "insufficient"
    return {
        "status": status,
        "eligible": eligible,
        "excluded": excluded,
        "reason": None if eligible else "no_comparable_groups",
    }, findings
