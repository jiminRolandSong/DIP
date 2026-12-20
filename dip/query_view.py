"""Server-rendered workspace dashboard. Only validated topics and identifiers."""

from datetime import UTC, datetime
from html import escape
from uuid import UUID

from dip.query_advisor import LABELS, TOPICS, Topic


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
