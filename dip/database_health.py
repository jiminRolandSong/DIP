"""Bounded PostgreSQL analysis over existing v2 observations, without I/O."""

from statistics import mean

from dip.telemetry import history

WINDOW = 3600
COUNTERS = ("hits", "reads", "deadlocks", "temp_files", "temp_bytes")


def analyze(rows: list[dict], end: int, *, live: bool, now: int | None = None) -> dict:
    """End is an inclusive UTC slot. Accept one earlier baseline for deltas."""
    reference = end if now is None else now
    start = end - WINDOW + 15
    items = []
    prior = None
    size = None
    change = None
    size_error = None
    for row in history([dict(r) for r in rows]):
        p = row["payload"]
        slot = row["slot"]
        state = p["status"]
        reason = row["rate_reason"]
        health = p.get("health")
        if reason or not health:
            size = change = size_error = None
        uptime = tps = ratio = files = volume = deadlocks = None
        quality = reason
        if state == "available":
            if (
                0 < p["restart"] <= p["target_time"] * 1_000_000
                and abs(p["observed"] - p["target_time"]) <= 5
            ):
                uptime = (p["target_time"] * 1_000_000 - p["restart"]) // 1_000_000
            if not reason:
                tps = row["commits_per_s"] + row["rollbacks_per_s"]
            if not health:
                quality = "counters unavailable"
            elif not reason:
                if not prior:
                    quality = "baseline"
                else:
                    delta = {k: health[k] - prior[k] for k in COUNTERS}
                    if min(delta.values()) < 0:
                        quality = "counter reset"
                        size = change = None
                    else:
                        requests = delta["hits"] + delta["reads"]
                        if requests:
                            ratio = 100 * delta["hits"] / requests
                        files = delta["temp_files"]
                        volume = delta["temp_bytes"]
                        deadlocks = delta["deadlocks"]
            if health and health.get("size_error"):
                size_error = health["size_error"]
                size = change = None
            elif health and health.get("size_bytes") is not None:
                value = health["size_bytes"]
                change = (
                    value - size["bytes"]
                    if size and slot - size["slot"] <= 330
                    else None
                )
                size = {"bytes": value, "slot": slot}
                size_error = None
        prior = health
        if slot < start:
            continue
        items.append(
            {
                "slot": slot,
                "observed": p.get("observed", slot),
                "status": state,
                "quality": quality,
                "uptime_seconds": uptime,
                "connections": health["connections"] if health else None,
                "max_connections": health["max_connections"] if health else None,
                "tps": tps,
                "cache_hit_pct": ratio,
                "deadlocks": deadlocks,
                "temp_files": files,
                "temp_bytes": volume,
                "size_bytes": health.get("size_bytes") if health else None,
            }
        )
    latest = items[-1] if items else None
    if size and end - size["slot"] > 330:
        size = change = None
    return {
        "start": start,
        "end": end,
        "live": live,
        "unfilled_slots": WINDOW // 15 - len(items),
        "previous_end": end - WINDOW if end - WINDOW >= reference - 604800 else None,
        "next_end": end + WINDOW if end + WINDOW <= reference else None,
        "stale": bool(
            latest and (reference if live else end) - latest["observed"] > 45
        ),
        "size": size,
        "size_change_bytes": change,
        "size_error": size_error,
        "items": items,
    }


def compare_phases(items):
    comparison = {}
    for phase in ("before", "during", "after"):
        points = [p for p in items if p["phase"] == phase]
        rates = [p["tps"] for p in points if p["tps"] is not None]
        comparison[phase] = {
            "slots": len(points),
            "valid": len(rates),
            "mean_tps": mean(rates)
            if len(rates) == len(points) and len(rates) >= 3
            else None,
            "peak_waiters": max(
                (p["waiters"] for p in points if p["session"]["quality"] == "database"),
                default=None,
            ),
        }
    baseline = comparison["before"]["mean_tps"]
    during = comparison["during"]["mean_tps"]
    change = 100 * (during / baseline - 1) if baseline and during is not None else None
    return comparison, change


def coverage_check(available, expected, waiting):
    return (
        "Review coverage and agent history."
        if available < expected
        else "Inspect the busiest lock window."
        if waiting
        else "Review incident history and session visibility."
    )
