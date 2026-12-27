"""Session evidence stays within one PostgreSQL snapshot."""

from collections import Counter
from datetime import UTC, datetime
from html import escape
from uuid import UUID

from dip.telemetry import LONG_SECONDS

WINDOW = 3600


def snapshot(row: dict) -> dict:
    p = row["payload"]
    base = {"slot": row["slot"], "observed": p["observed"]}
    if p["status"] != "available":
        return base | {"quality": p["status"]}
    base["database_connections"] = (p.get("health") or {}).get("connections")
    data = p.get("sessions")
    if not isinstance(data, dict):
        return base | {"quality": data or "not collected"}
    edges = data.get("links", [])
    counts = Counter(edge["blocker"] for edge in edges)
    longest = max(
        (edge["wait_ms"] for edge in edges if edge["wait_ms"] is not None), default=None
    )
    leaders = sorted(
        node for node, count in counts.items() if count == max(counts.values())
    )
    return base | {
        "quality": data["visibility"],
        "counts": {
            k: v for k, v in data.items() if k not in ("links", "visibility", "partial")
        },
        "links": edges,
        "partial": data.get("partial", False),
        "max_wait_ms": longest,
        "top_blockers": leaders,
        "max_direct_waiters": max(counts.values(), default=None),
    }


def analyze(rows: list[dict], end: int, now: int, live: bool) -> dict:
    start = end - WINDOW + 15
    items = [snapshot(r) for r in rows if start <= r["slot"] <= end]
    measured = [item for item in items if "counts" in item]
    return {
        "start": start,
        "end": end,
        "live": live,
        "threshold_s": LONG_SECONDS,
        "stale": bool(live and items and now - items[-1]["observed"] > 45),
        "previous_end": end - WINDOW if end - WINDOW >= now - 604800 else None,
        "next_end": end + WINDOW if end + WINDOW <= now else None,
        "measured_slots": len(measured),
        "contended_slots": sum(item["counts"]["lock_waiters"] > 0 for item in measured)
        if measured
        else None,
        "items": items,
    }


def stamp(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:%M:%S")


def duration(value, unit="s"):
    return "—" if value is None else f"{value:,} {unit}"


def evidence(item):
    counts = item.get("counts")
    if counts is None:
        return f"<p>Session details unavailable · {escape(item['quality'])}. Check agent support and visibility.</p>"
    notes = []
    if item["quality"] == "visible":
        notes.append(
            "Restricted visibility. Counts cover visible clients only. Other sessions may be hidden."
        )
    if item["partial"]:
        notes.append(
            "Incomplete graph. A blocker may be hidden, gone or outside the sample limits."
        )
    if counts["long_queries"]:
        notes.append(
            "Active statements reached the duration threshold. Time includes waiting."
        )
    if counts["long_transactions"]:
        notes.append(
            "Open transactions reached the duration threshold. Check transaction boundaries."
        )
    graph = ""
    if item["links"]:
        leaders = " · ".join(f"S{n}" for n in item["top_blockers"])
        notes.append(
            f"Largest observed direct impact · {leaders} · {item['max_direct_waiters']} waiter(s) each."
        )
        if any(e["idle_transaction"] for e in item["links"]):
            notes.append(
                "An idle transaction is blocking another session. Check whether its client is waiting for input."
            )
        for e in item["links"]:
            state = "Idle in transaction" if e["idle_transaction"] else "Blocker"
            graph += f"""<li><span><b>S{e["blocker"]}</b> {state}<small>Transaction · {duration(e["transaction_s"])}</small></span>
            <strong aria-label="blocks">→</strong><span><b>S{e["waiter"]}</b> Waiting<small>Lock wait · {duration(e["wait_ms"], "ms")}</small></span></li>"""
        graph = f'<ul class="locks">{graph}</ul>'
    elif counts["lock_waiters"]:
        notes.append("Lock waits observed. Direct blockers could not be confirmed.")
    else:
        notes.append("No lock waits observed among these clients at sample time.")
    ages = f"Oldest active statement · {duration(counts['oldest_query_s'])}　Oldest transaction · {duration(counts['oldest_transaction_s'])}"
    return (
        "".join(f"<p>{line}</p>" for line in notes) + graph + f"<small>{ages}</small>"
    )


def render(source: UUID, data: dict) -> str:
    links = "".join(
        f'<a href="/sessions/{source}?end={data[key]}">{label}</a>'
        for key, label in (
            ("previous_end", "← Previous hour"),
            ("next_end", "Next hour →"),
        )
        if data[key] is not None
    )
    items = data["items"]
    top = f"""<a href="/">← Workspace</a><h1>Sessions &amp; locks</h1>
    <div class="row">{links}<a href="/sessions/{source}">Latest hour ↻</a></div>
    <p>{stamp(data["start"])} – {stamp(data["end"])} UTC · {len(items)} / 240 slots</p>"""
    if not items:
        return top + "<p>No samples in this hour.</p>"
    last = items[-1]
    status = (
        "Historical" if not data["live"] else "Stale" if data["stale"] else "Latest"
    )
    connections = last.get("database_connections")
    cards = (
        f"<p>Database connections · {connections:,} including the observer</p>"
        if connections is not None
        else ""
    )
    if c := last.get("counts"):
        values = [
            ("Active", c["running"]),
            ("Idle", c["idle"]),
            ("Idle in transaction", c["idle_tx"]),
            ("Other", c["other"]),
            ("Long statements", c["long_queries"]),
            ("Oldest active", duration(c["oldest_query_s"])),
            ("Long transactions", c["long_transactions"]),
            ("Oldest transaction", duration(c["oldest_transaction_s"])),
            ("Lock waiters", c["lock_waiters"]),
            ("Longest linked wait", duration(last["max_wait_ms"], "ms")),
        ]
        cards += (
            '<dl class="health">'
            + "".join(
                f"<div><dt>{label}</dt><dd>{value}</dd></div>"
                for label, value in values
            )
            + "</dl>"
        )
    history = ""
    ticks = []
    for item in reversed(items):
        at = stamp(item["observed"])[11:]
        counts = item.get("counts")
        label = escape(item["quality"])
        if counts:
            label += f" · {counts['running']} active · {counts['idle']} idle · {counts['idle_tx']} idle in transaction · {counts['lock_waiters']} waiting"
            shade = (
                "wait"
                if counts["lock_waiters"]
                else "long"
                if counts["long_queries"] or counts["long_transactions"]
                else "quiet"
            )
            ticks.append(
                f'<rect x="{(item["slot"] - data["start"]) // 15 * 3}" width="2.5" height="18" class="{shade}"><title>{at} · {label}</title></rect>'
            )
            label += f" · {counts['long_queries']} long statements · {counts['long_transactions']} long transactions"
        history += (
            f"<details><summary>{at} · {label}</summary>{evidence(item)}</details>"
        )
    contended = data["contended_slots"]
    return (
        top
        + f"""<article><strong>{status} · {stamp(last["observed"])} UTC</strong>{cards}
    {evidence(last)}<small>Long means at least {LONG_SECONDS} seconds. Only visible client backends in this database are counted, excluding this probe. Session numbers apply to one snapshot. A dash means unknown.</small></article>
    <article><h2>Lock waits · {contended if contended is not None else "—"} of {data["measured_slots"]} measured slots</h2>
    <svg class="plot" role="img" aria-label="Session samples from oldest to newest" viewBox="0 0 720 18">{"".join(ticks)}</svg>
    <p>Red · lock wait　Amber · long activity　Green · neither observed　Blank · missing or unavailable</p>
    <small>15-second snapshots can miss short waits. These counts measure sampled slots, not continuous duration.</small></article>
    <h2>Sample evidence · UTC</h2>{history}"""
    )
