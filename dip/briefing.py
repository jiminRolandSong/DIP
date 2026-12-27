"""Bounded evidence for private incident and weekly explanations."""

from html import escape

from dip.health_view import number, stamp

GUIDE = {
    "signal": (
        "The agent stopped reporting.",
        "A network interruption can also hide a healthy database.",
        "Check agent uptime and heartbeat delivery.",
    ),
    "delivery": (
        "Fresh samples stopped arriving while contact continued.",
        "Queue backlog or clock skew can delay delivery.",
        "Compare queue depth and sample timestamps.",
    ),
    "observation": (
        "Repeated database polls failed.",
        "Permissions or connectivity can interrupt sampling.",
        "Check observer access and target availability.",
    ),
    "contention": (
        "Lock waiters persisted across three database-wide samples.",
        "Different sessions may be waiting in each sample.",
        "Inspect blocker graphs and transaction ages at onset.",
    ),
}


def explain(report):
    headline, alternative, check = GUIDE[report["rule"]]
    points = report["items"]
    during = [p for p in points if p["phase"] == "during"]
    facts = []
    if report["change_pct"] is not None:
        facts.append(
            {
                "text": f"Mean transaction rate changed by {report['change_pct']:+.1f}% versus the preceding window.",
                "slot": during[0]["slot"],
            }
        )
    full = [p for p in during if p["session"]["quality"] == "database"]
    if full:
        peak = max(full, key=lambda p: p["waiters"])
        facts.append(
            {
                "text": f"Peak lock waiters in {len(full)} database-wide incident samples: {peak['waiters']}.",
                "slot": peak["slot"],
            }
        )
    return {
        "headline": headline,
        "alternative": alternative,
        "check": check,
        "second": "Compare the incident window with the nearest complete health samples.",
        "facts": facts,
        "limit": "A timing overlap cannot establish cause. Missing samples and limited visibility restrict comparison.",
    }


def weekly(data):
    totals = {
        k: sum(d[k] for d in data["days"])
        for k in (
            "available",
            "samples",
            "incidents",
            "recovered",
            "full_slots",
            "waiting",
        )
    }
    expected = (data["end"] - data["start"]) // 15
    days = [
        d
        | {
            "start": data["start"] + i * 86400,
            "expected": min(5760, expected - i * 5760),
        }
        for i, d in enumerate(data["days"])
    ]
    facts = []
    if totals["samples"]:
        worst = max(days, key=lambda d: d["expected"] - d["available"])
        facts.append(
            {
                "text": f"{totals['available']:,} of {expected:,} expected slots had available observations.",
                "slot": worst["start"],
            }
        )
        if totals["full_slots"]:
            peak = max(days, key=lambda d: d["waiting"])
            facts.append(
                {
                    "text": f"Lock waiters appeared in {totals['waiting']:,} of {totals['full_slots']:,} database-wide samples.",
                    "slot": peak["start"],
                }
            )
    missing = expected - totals["samples"]
    check = (
        "Review coverage and agent history."
        if totals["available"] < expected
        else "Inspect the busiest lock window."
        if totals["waiting"]
        else "Review incident history and session visibility."
    )
    return data | {
        "days": days,
        "expected": expected,
        "missing": missing,
        "totals": totals,
        "insight": {
            "headline": f"{totals['incidents']} incidents opened in this window. {totals['recovered']} have recovered.",
            "facts": facts,
            "alternative": "Missing history can include time before registration or after a token change.",
            "limit": "Coverage measures telemetry. It cannot establish database uptime.",
            "check": check,
            "second": "Compare the daily connection peaks and incident counts before investigating demand.",
        },
    }


def panel(info):
    mode = "Verified rules" if info["facts"] else "Insufficient sample evidence"
    links = "".join(
        f'<li>{escape(f["text"])} <a href="#slot-{f["slot"]}">{stamp(f["slot"])} UTC</a></li>'
        for f in info["facts"]
    )
    return f"""<article><small>Evidence guide · {mode}</small><h2>{escape(info["headline"])}</h2>
    <ul>{links}</ul><p>{escape(info["alternative"])}</p><strong>{escape(info["check"])}</strong>
    <p>{escape(info["limit"])}</p></article>"""


def render(data, source, review=""):
    t = data["totals"]
    body = ""
    for d in data["days"]:
        end = min(data["end"], d["start"] + 86400) - 15
        waits = f"{d['waiting']} / {d['full_slots']}" if d["full_slots"] else "—"
        body += f"""<tr id="slot-{d["start"]}"><td><a href="/health/{source}?end={end}">{stamp(d["start"])}</a></td>
        <td>{d["available"]} / {d["expected"]}</td><td>{d["expected"] - d["samples"]}</td>
        <td>{number(d["connections"])}</td><td>{waits}</td><td>{d["incidents"]}</td></tr>"""
    return f"""<div class="row"><a href="/">← Workspace</a><a href="/incidents">Notification center</a></div>
    <h1>Weekly report · {escape(data["label"])}</h1>
    <p>{stamp(data["start"])} – {stamp(data["end"])} UTC · end excluded</p>
    <dl class="health"><div><dt>Coverage</dt><dd>{100 * t["samples"] / data["expected"]:.2f}%</dd></div>
    <div><dt>Missing slots</dt><dd>{data["missing"]:,}</dd></div><div><dt>Unavailable</dt><dd>{t["samples"] - t["available"]:,}</dd></div></dl>
    {panel(data["insight"])}{review}<h2>Daily evidence</h2><small>Rolling 24-hour intervals. The last excludes three pending slots. Select a start time to inspect the final hour of that interval.</small>
    <table><thead><tr><th>Start UTC</th><th>Available / expected</th><th>Missing</th><th>Peak connections</th><th>Waits / full samples</th><th>Opened</th></tr></thead>
    <tbody>{body}</tbody></table><p>— means unmeasured. Waits count samples with lock waiters under database-wide visibility.</p>"""
