"""Server-rendered, script-free health charts for the private workspace."""

from datetime import UTC, datetime
from html import escape
from uuid import UUID


def stamp(slot):
    return datetime.fromtimestamp(slot, UTC).strftime("%Y-%m-%d %H:%M:%S")


def number(value, unit=""):
    if value is None:
        return "—"
    return (f"{value:,.2f}" if isinstance(value, float) else f"{value:,}") + unit


def duration(value):
    if value is None:
        return "—"
    return f"{value // 86400}d {value // 3600 % 24:02}:{value // 60 % 60:02}:{value % 60:02}"


def chart(data, key, title, unit="", *, slots=240):
    points = [(r["slot"], r[key]) for r in data["items"] if r[key] is not None]
    if not points:
        return ""
    peak = 100 if key == "cache_hit_pct" else max(v for _, v in points)
    bars = []
    for slot, value in points:
        x = (slot - data["start"]) // 15 * (720 / slots)
        height = round(76 * value / (peak or 1), 2)
        bars.append(
            f'<rect x="{x}" y="{80 - height}" width="{720 / slots - 0.5}" height="{height + 1}"><title>{stamp(slot)} UTC · {number(value, unit)}</title></rect>'
        )
    return f"""<article><div class="row"><strong>{title}</strong><small>Scale 0 – {number(peak, unit)}</small></div>
        <svg class="plot" role="img" aria-label="{title}" viewBox="0 0 720 84">{"".join(bars)}</svg>
        <div class="row"><small>{stamp(data["start"])[11:]}</small><small>{stamp(data["end"])[11:]} UTC</small></div></article>"""


def render(source: UUID, data: dict) -> str:
    end = data["end"]
    items = data["items"]
    links = "".join(
        f'<a href="/health/{source}?end={data[key]}">{label}</a>'
        for key, label in (
            ("previous_end", "← Previous hour"),
            ("next_end", "Next hour →"),
        )
        if data[key] is not None
    )
    top = f"""<a href="/">← Workspace</a><h1>PostgreSQL health</h1>
    <div class="row">{links}
    <a href="/health/{source}">Latest hour ↻</a></div>
    <p>{stamp(data["start"])} – {stamp(end)} UTC · {len(items)} / 240 slots</p>"""
    if not items:
        return top + "<p>No samples in this hour. Check the agent and refresh.</p>"
    last = items[-1]
    status = (
        "Connected"
        if last["status"] == "available"
        else "Probe · " + escape(last["status"])
    )
    if data["stale"]:
        status = "Stale · last probe " + escape(last["status"])
    if not data["live"]:
        status = "Historical · " + escape(last["status"])
    size = data["size"]
    tiles = [
        ("Server uptime", duration(last["uptime_seconds"])),
        ("Database connections", number(last["connections"])),
        ("Server max connections", number(last["max_connections"])),
        ("Transactions / s", number(last["tps"])),
        ("Buffer cache hits", number(last["cache_hit_pct"], "%")),
        ("Database size", number(size["bytes"] / 1_000_000, " MB") if size else "—"),
        ("Size change", number(data["size_change_bytes"], " B")),
        ("Deadlocks", number(last["deadlocks"])),
        ("Temp files", number(last["temp_files"])),
        ("Temp writes", number(last["temp_bytes"], " B")),
    ]
    cards = "".join(
        f"<div><dt>{title}</dt><dd>{value}</dd></div>" for title, value in tiles
    )
    measured = (
        "Size measured " + stamp(size["slot"]) + " UTC"
        if size
        else "Size · " + escape(data["size_error"] or "unavailable")
    )
    quality = escape(last["quality"] or "comparable")
    plots = (
        chart(data, "tps", "Transactions / s")
        + chart(data, "connections", "Database connections")
        + chart(data, "cache_hit_pct", "Buffer cache hits", "%")
        + chart(data, "size_bytes", "Database size", " B")
    )
    rows = "".join(
        f"""<tr><td>{stamp(r["slot"])[11:]}</td><td>{escape(r["quality"] or "OK")}</td>
        <td>{number(r["connections"])}</td><td>{number(r["tps"])}</td><td>{number(r["cache_hit_pct"])}</td>
        <td>{number(r["deadlocks"])}</td><td>{number(r["temp_files"])}</td><td>{number(r["temp_bytes"])}</td><td>{number(r["size_bytes"])}</td></tr>"""
        for r in reversed(items)
    )
    return (
        top
        + f"""<article><strong>{status}</strong><p>Last sample · {stamp(last["observed"])} UTC · {quality}</p>
    <dl class="health">{cards}</dl><small>{measured}. Change since the preceding size reading.
    Connections include the observer. The server limit is shared across databases.</small></article>
    <p>Deadlocks and temp activity are changes since the previous sample. TPS includes commits and rollbacks.
    Dashes and chart gaps indicate unavailable values. Cache ratio requires block requests.</p>
    {plots}<details><summary>Sample details · UTC</summary><table><thead><tr><th>Time</th><th>Quality</th><th>Connections</th><th>TPS</th><th>Hits %</th><th>Deadlocks</th><th>Temp files</th><th>Temp B</th><th>Size B</th></tr></thead><tbody>{rows}</tbody></table></details>"""
    )
