"""Server-rendered workspace dashboard. Only validated topics and identifiers."""

from datetime import UTC, datetime
from html import escape
from uuid import UUID

from dip.query_advisor import LABELS, TOPICS, Topic

# Shown when the newest sample has no or only some query groups. Remedies are
# for the database owner. Nothing here runs against a database.
POSTGRESQL = {
    "restricted": (
        "Query statistics are hidden",
        "PostgreSQL shows a login only its own statements. The database owner can choose to allow more. Know the risk first. Anyone holding the observer password can then read the SQL text and session details of every login on this server. DIP itself never reads or sends SQL text. To allow it, run <code>GRANT pg_read_all_stats TO observer WITH INHERIT TRUE, SET FALSE;</code> as an admin. <code>REVOKE pg_read_all_stats FROM observer;</code> undoes it.",
    ),
    "absent": (
        "pg_stat_statements is not installed",
        "The database owner adds <code>pg_stat_statements</code> to <code>shared_preload_libraries</code>, restarts PostgreSQL and runs <code>CREATE EXTENSION pg_stat_statements</code> in this database.",
    ),
    "denied": (
        "The observer was refused",
        "Run <code>verify</code> or <code>doctor</code> on the Agent PC. It names the permission to review. Never switch to an admin login.",
    ),
    "unsupported": (
        "Query statistics are switched off",
        "Check that <code>pg_stat_statements</code> is in <code>shared_preload_libraries</code> and that <code>pg_stat_statements.track</code> is not <code>none</code>.",
    ),
    "empty": (
        "No statements recorded yet",
        "Statistics are readable, but no other login has completed a statement in this database since the last reset. Check that the Agent is connected to the database your application uses.",
    ),
}
COMMON = {
    "timeout": (
        "The statistics query timed out",
        "The Agent stops after two seconds to protect the database. It tries again every 15 seconds.",
    ),
    "unavailable": (
        "Query statistics could not be read",
        "Check that the database is running and that the Agent can connect.",
    ),
    "partial": (
        "Showing the heaviest query groups only",
        "This database has more groups than one sample holds (at most 100, by total execution time since the last reset). Groups outside the list are not compared, so no signal here does not mean no problem there.",
    ),
}


def notice(state: str | None, engine: str | None) -> str:
    """Explain a gap in plain words. Empty when everything is visible."""
    found = COMMON.get(state)
    if engine == "postgresql":
        found = found or POSTGRESQL.get(state)
    elif not found and state not in (None, "complete"):
        found = (
            "No query groups to show",
            "Check the observer grants and statement statistics in the setup guide.",
        )
    if not found:
        return ""
    return (
        f'<article role="status"><strong>{found[0]}</strong><p>{found[1]}</p></article>'
    )


def dashboard(source: UUID, report: dict, topic: Topic) -> str:
    end = report["end"]
    when = datetime.fromtimestamp(end, UTC).strftime("%d %b %Y · %H:%M:%S UTC")
    answer = report["copilot"]
    groups = report["ranking"]
    samples = report["evidence"]
    mode = {
        "rules": "Rules",
        "local_model": "Local AI · evidence order",
        "insufficient": "Insufficient evidence",
    }[answer["source"]]
    tabs = "".join(
        f'<a aria-current="{str(t == topic).lower()}" href="?topic={t}&amp;end={end}">{label}</a>'
        for t, label in TOPICS.items()
    )
    details = "<p>Compare 25 consecutive samples with sufficient calls. Missing or restricted data is never zero.</p>"
    if "group" in answer:
        first, second = answer["observations"]
        details = f"""<p><code>{answer["group"][:8]}</code> · {first} {second}</p>
          <p>{answer["alternative"]}</p><strong>Next check</strong> · {answer["next_check"]}
          <p>{answer["caveat"]}</p>"""
    lines = []
    for n, g in enumerate(groups, 1):
        b, c = g["baseline"], g["current"]
        peak = groups[0]["current"]["execution_ms_per_s"]
        label = " · ".join(LABELS[s] for s in g["signals"]) or "No match"
        lines.append(f"""<tr><td>{n:02}</td><td><code title="{g["group"]}">{g["group"][:8]}</code></td>
          <td><meter max="{peak or 1}" value="{c["execution_ms_per_s"]}"></meter> {c["execution_ms_per_s"]:,.2f}</td>
          <td>{b["mean_ms"]:,.2f} → {c["mean_ms"]:,.2f}</td><td>{c["calls_per_s"]:,.2f}</td>
          <td>{c["lock_samples"] if c["lock_samples"] is not None else "—"}</td><td>{label}</td></tr>""")
    evidence = "".join(
        f"<li>{datetime.fromtimestamp(s['slot'], UTC):%H:%M:%S} · <code>{escape(s['id'])}</code></li>"
        for s in samples
    )
    return f"""<div class="query-lab">
      <div class="query-nav"><a href="/">← Workspace</a><span>{report["engine"] or "Awaiting agent"} · {str(source)[:8]}</span></div>
      <h1>Query performance</h1>
      <div class="query-nav"><span>{when}</span><a href="?end={end - 360}&amp;topic={topic}">← Previous 6 min</a><a href="?topic={topic}">Latest</a></div>
      {notice(report["visibility"], report["engine"])}
      <div class="query-grid">
      <article><strong>DBA Copilot</strong> · {mode}
      <nav>{tabs}</nav><h2>{answer["message"]}</h2>{details}</article>
      <article><strong>Comparison window</strong><h2>{len(samples)} / 25 observations</h2>
        <p>5 min baseline → 1 min current</p>
        <p>{len(groups)} eligible groups · {len(report["assessment"].get("excluded", {}))} excluded</p>
        <a href="/api/v2/installations/{source}/performance?end={end}&amp;topic={topic}">Inspect evidence JSON ↗</a></article>
      </div>
      <h2>Query ranking</h2><p>Current execution time per second · sampled locks count intervals, not duration</p>
      <div class="query-table" tabindex="0"><table><thead><tr><th>#</th><th>Group</th><th>Load · ms/s</th><th>Mean · ms</th><th>Calls/s</th><th>Locks</th><th>Signal</th></tr></thead>
      <tbody>{"".join(lines) or '<tr><td colspan="7">No comparable groups</td></tr>'}</tbody></table></div>
      <details><summary>Sample references · UTC</summary><ol>{evidence}</ol></details>
      </div>"""
