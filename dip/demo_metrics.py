"""Bounded public projection for the dedicated synthetic installation only."""

from dip import database_health, sessions

DAY = 5760
WEEK = 7 * DAY
MASK = (1 << WEEK) - 1


class Coverage:
    """Four bits per slot, including late deliveries. Never keep historical graphs."""

    def __init__(self):
        self.end = 0
        self.first = None
        self.bits = [0] * 4

    def add(self, row):
        index = row["slot"] // 15
        p = row["payload"]
        s = p.get("sessions")
        full = isinstance(s, dict) and s["visibility"] == "database"
        flags = (True, p["status"] == "available", full, full and s["lock_waiters"])
        shift = min(WEEK, max(0, index - self.end))
        self.end = max(index, self.end)
        offset = self.end - index
        if offset >= WEEK:
            return
        self.first = min(index, self.first if self.first is not None else index)
        bit = 1 << offset
        for i, present in enumerate(flags):
            value = (self.bits[i] << shift) & MASK
            self.bits[i] = value | bit if present else value & ~bit

    def report(self, now):
        if self.first is None:
            return []
        end = now // 15
        days = []
        for i in range(7):
            last = end - i * DAY
            length = min(DAY, last - self.first + 1)
            if length <= 0:
                break
            offset = self.end - last
            if offset <= -length:
                counts = [0] * 4
            else:
                mask = (1 << (length + min(offset, 0))) - 1
                counts = [((v >> max(offset, 0)) & mask).bit_count() for v in self.bits]
            days.append([length, *counts])
        return days


def latest(rows):
    end = rows[-1]["slot"]
    health = database_health.analyze(rows, end, live=True)
    point = health["items"][-1]
    size = health["size"]
    session = sessions.snapshot(rows[-1])
    labels = {}

    def label(n):
        return labels.setdefault(n, len(labels) + 1)

    return {
        "health": {
            k: point[k]
            for k in (
                "status",
                "quality",
                "uptime_seconds",
                "connections",
                "max_connections",
                "cache_hit_pct",
                "deadlocks",
                "temp_files",
                "temp_bytes",
            )
        }
        | {
            "bytes": size["bytes"] if size else None,
            "size_age": end - size["slot"] if size else None,
            "size_error": health["size_error"],
        },
        "scope": session["quality"],
        "counts": {
            k: session["counts"][k]
            for k in (
                "running",
                "idle",
                "idle_tx",
                "other",
                "long_queries",
                "long_transactions",
                "oldest_query_s",
                "oldest_transaction_s",
                "lock_waiters",
            )
        }
        if "counts" in session
        else None,
        "partial": session.get("partial", False),
        "links": [
            [
                label(e["blocker"]),
                label(e["waiter"]),
                e["wait_ms"],
                e["idle_transaction"],
                e["transaction_s"],
            ]
            for e in session.get("links", [])
        ],
    }


def compare(rows, end):
    """M28 completeness rules for the same 20 + 4 intervals as the query trace."""
    by_slot = {r["slot"]: r for r in rows}
    points = database_health.analyze(rows, end, live=False)["items"]
    items = []
    for point in points:
        if point["slot"] <= end - 360:
            continue
        s = sessions.snapshot(by_slot[point["slot"]])
        items.append(
            {
                "phase": "before" if point["slot"] <= end - 60 else "during",
                "tps": point["tps"],
                "session": s,
                "waiters": s.get("counts", {}).get("lock_waiters"),
            }
        )
    comparison, change = database_health.compare_phases(items)
    return [comparison[k]["mean_tps"] for k in ("before", "during")] + [
        change,
        comparison["during"]["peak_waiters"],
        sum(
            i["phase"] == "during" and i["session"]["quality"] == "database"
            for i in items
        ),
    ]
