"""Private incident timeline over retained observations. All slots are UTC seconds."""

from datetime import datetime
from html import escape
from statistics import mean
from typing import Literal

from dip import briefing, database_health, sessions
from dip.alerts import RULES
from dip.health_view import chart, duration, number, stamp

Filter = Literal["all", "open", "acknowledged", "recovered", "disabled"]
Focus = Literal["onset", "closure"]


def epoch(value):
    return int(datetime.fromisoformat(value).timestamp())


def state(event):
    if event["closed"]:
        return event["outcome"]
    return "acknowledged" if event["acknowledged"] else "open"


def center(data, status: Filter):
    cards = []
    for event in data["incidents"]:
        current = state(event)
        if status != "all" and current != status:
            continue
        cards.append(f"""<article class="installation"><div class="row"><b>{escape(event["label"])}</b>
        <span class="signal">{current}</span></div>
        <h3><a href="/incidents/{event["id"]}">{RULES[event["rule"]]}</a></h3>
        <p>{escape(event["evidence"]["reason"])}</p>
        <small>Opened {stamp(epoch(event["opened"]))} UTC</small></article>""")
    filters = " · ".join(
        f'<a href="/incidents?status={s}">{s.title()}</a>'
        for s in ("all", "open", "acknowledged", "recovered", "disabled")
    )
    return f"""<a href="/">← Workspace</a><h1>Notification center</h1>
    <p>{filters}</p><h2>{status.title()} · {len(cards)}</h2>
    <small>Up to 400 incidents, open first. Owners can acknowledge open incidents in the workspace.
    Muting pauses notifications. Detection continues.
    Lock alerts require three consecutive database-wide samples with waiters.
    Restricted or visible-only sessions cannot trigger or clear them.</small>
    {"".join(cards) or "<p>No matching incidents.</p>"}"""


def window(event, focus: Focus, now):
    onset = event["evidence"].get("first_slot", epoch(event["opened"]) // 15 * 15)
    closed = epoch(event["closed"]) if event["closed"] else None
    anchor = closed // 15 * 15 if focus == "closure" and closed is not None else onset
    return onset, closed, anchor - 300, min(anchor + 300, now // 15 * 15)


def analyze(event, notices, rows, focus: Focus, now):
    onset, closed, start, end = window(event, focus, now)
    health = database_health.analyze(rows, end, live=False, now=now)
    metrics = {item["slot"]: item for item in health["items"]}
    snapshots = {r["slot"]: sessions.snapshot(r) for r in rows}
    items = []
    for slot in range(start, end + 1, 15):
        phase = (
            "before"
            if slot < onset
            else "after"
            if closed is not None and slot >= closed
            else "during"
        )
        metric = metrics.get(slot, {"status": "missing", "tps": None})
        session = snapshots.get(slot, {"quality": "missing"})
        items.append(
            metric
            | {
                "slot": slot,
                "phase": phase,
                "session": session,
                "waiters": session.get("counts", {}).get("lock_waiters"),
            }
        )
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
    timeline = [
        (epoch(event[k]), k) for k in ("opened", "acknowledged", "closed") if event[k]
    ]
    timeline.extend(
        (epoch(n["delivered"]), n["transition"] + " notice delivered")
        for n in notices
        if n["incident"] == event["id"]
    )
    return {
        "rule": event["rule"],
        "label": event["label"],
        "state": state(event),
        "reason": event["evidence"]["reason"],
        "timeline": sorted(timeline, key=lambda t: t[0]),
        "duration_s": max(
            0, (closed if closed is not None else now) - epoch(event["opened"])
        ),
        "onset": onset,
        "closed": closed,
        "focus": focus,
        "start": start,
        "end": end,
        "comparison": comparison,
        "change_pct": change,
        "items": items,
        "missing": sum(p["status"] == "missing" for p in items),
    }


def render(data, source, review=""):
    nav = '<a href="?focus=onset">Onset</a>'
    if data["closed"] is not None:
        nav += ' · <a href="?focus=closure">Closure</a>'
    log = "".join(f"<li>{stamp(t)} · {title}</li>" for t, title in data["timeline"])
    summary = "".join(
        f"""<article><b>{phase.title()}</b><h3>{number(c["mean_tps"])} TPS</h3>
    <small>{c["valid"]}/{c["slots"]} valid rates · Peak database lock waiters observed {number(c["peak_waiters"])}</small></article>"""
        for phase, c in data["comparison"].items()
    )
    frames = []
    for item in data["items"]:
        slot = item["slot"]
        session = item["session"]
        counts = session.get("counts", {})
        detail = sessions.evidence(session)
        frames.append(f"""<details id="slot-{slot}"><summary>{stamp(slot)} · {item["phase"]} · {number(item["tps"])} TPS · {number(item["waiters"])} waiting</summary>
        <p>{escape(item["status"])} · {escape(item.get("quality") or "measured")} · Sessions {escape(session["quality"])}</p>
        <p>Running {number(counts.get("running"))} · Idle {number(counts.get("idle"))} · Idle in transaction {number(counts.get("idle_tx"))}
        · Connections {number(item.get("connections"))} · Cache hit {number(item.get("cache_hit_pct"), "%")}</p>
        {detail}<p><a href="/copilot/{source}?end={slot}">Query performance</a> ·
        <a href="/health/{source}?end={slot}">Health history</a> · <a href="/sessions/{source}?end={slot}">Session history</a></p></details>""")
    return f"""<a href="/incidents">← Notification center</a>
    <h1>{RULES[data["rule"]]}</h1><p>{escape(data["label"])} · {data["state"]} · {duration(data["duration_s"])}</p>
    <p>{escape(data["reason"])}</p><ol>{log}</ol><small>UTC · Deliveries from the latest 100 notifications.</small>
    {briefing.panel(data["insight"]) if "insight" in data else ""}{review}
    <h2>Replay · {data["focus"].title()}</h2>{nav}
    <p>{stamp(data["start"])} – {stamp(data["end"])} UTC · {data["missing"]} missing slots</p>
    <small>Up to five minutes each side. Seven-day sample history. Missing or expired values appear as —.
    Onset uses the first triggering lock sample or the detection slot. Closure can include policy disablement.</small>
    <div class="health">{summary}</div><p>During vs before · {number(data["change_pct"], "%")}</p>
    <small>Each mean needs at least three consecutive valid rates and complete coverage in this window.
    Earlier activity is a reference only. Changes do not establish cause.</small>
    {chart(data, "tps", "Transactions / s", "", slots=len(data["items"])) if data["items"] else ""}
    <h2>15-second snapshots</h2><p>Session numbers apply to one snapshot only. Expand a row to inspect blockers and performance.</p>
    {"".join(frames)}"""
