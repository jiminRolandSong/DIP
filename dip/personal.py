"""Workspace invitation and first-sample flow."""

import re
import secrets
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from time import time

from anyio import to_thread
from fastapi import Response
from fastapi.responses import RedirectResponse

from dip.adapters.accounts import Identity
from dip.adapters.personal import PersonalAccounts
from dip.alerts import inbox
from dip.enrollment import card, page
from dip.origin import DEMO_HOST
from dip.performance import visibility
from dip.portal import fingerprint
from dip.query_view import notice


async def change(
    accounts: PersonalAccounts, digest: str, values: dict[str, str], host: str
) -> Response:
    action = values.get("action")
    value = values.get("value", "").strip()
    code = None
    if action == "invite" and set(values) == {"action"}:
        code = secrets.token_urlsafe(32)
        value = fingerprint(code)
    elif set(values) != {"action", "value"} or not (
        (action == "rename" and 1 <= len(value) <= 64 and value.isprintable())
        or (action == "disable" and re.fullmatch("[a-z0-9_]{3,32}", value))
        or (action == "cancel" and re.fullmatch("[a-f0-9-]{36}", value))
    ):
        return Response(status_code=400)
    if not await to_thread.run_sync(accounts.change, digest, action, value):
        return page(
            '<p role="alert">Action unavailable. Check active invitations and members.</p><a href="/">Return</a>',
            409,
        )
    if code:
        return page(f"""<h1>Invite a viewer</h1>
        <p>Open https://{escape(host)}/signup in a separate browser session.
        This single-use code expires in 24 hours and is shown once.</p>
        <label>Invitation code<input readonly autocomplete="off" spellcheck="false" value="{code}"></label>
        <a href="/">Manage members →</a>""")
    return RedirectResponse("/", 303)


def control(action: str, value: str, label: str) -> str:
    return f"""<form method="post" action="/team">
    <input type="hidden" name="value" value="{escape(value)}">
    <button class="secondary" name="action" value="{action}">{label}</button></form>"""


def settings(team: dict, name: str) -> str:
    members = "".join(
        f"""<div class="row">@{escape(m["handle"])} · {m["role"]}
    {control("disable", m["handle"], "Disable viewer") if m["role"] == "viewer" else ""}</div>"""
        for m in team["members"]
    )
    invites = "".join(
        f"""<div class="row">Expires {escape(i["expires"][:19].replace("T", " "))} UTC
    {control("cancel", i["id"], "Cancel invitation")}</div>"""
        for i in team["pending"]
    )
    return f"""<article id="members"><h2>Members</h2>{members}
    <p>Viewers can read all database metrics in this workspace. Disabling a viewer is permanent.</p>
    {invites}<form method="post" action="/team">
    <button name="action" value="invite">Invite viewer</button></form></article>
    <details><summary>Workspace settings</summary>
    <form method="post" action="/team"><label>Workspace name<input name="value" maxlength="64" value="{name}" required></label>
    <button name="action" value="rename">Rename</button></form></details>"""


async def dashboard(
    accounts: PersonalAccounts,
    user: Identity,
    digest: str,
    hosted: bool = False,
    available: bool = False,
) -> Response:
    owner = await to_thread.run_sync(accounts.owner, digest)
    items = await to_thread.run_sync(accounts.inventory, digest)
    name = escape(user.organization)
    alerts = await to_thread.run_sync(accounts.alerts, digest)
    now = time()
    cards = []
    states = []
    for item in items:
        stream = alerts["streams"].get(str(item.id))
        if hosted:
            if stream and stream.get("revision") != str(item.revision):
                states.append("Installation changed")
                cards.append("<p>Installation changed. Refresh the workspace.</p>")
                continue
            state = connection_state(item, stream, now)[1]
            states.append(state)
            cards.append(f'<div class="snapshot">Agent · {state}</div>')
        cards.append(card(item, now, stream, readonly=not owner, weekly=True))
    setup = ""
    if owner:
        if hosted:
            availability = (
                "Windows x64 installer available. Verify the publisher and test locally before registering."
                if available
                else "Signed download unavailable. Wait for the approved installer before registering a Windows Agent."
            )
            setup = f"""<article id="register"><h2>Connect a database</h2>
            <p>{availability}</p><a class="watch" href="/download">Windows setup guide</a>
            <details><summary>Advanced · Terminal setup for a synthetic lab</summary>
            <p>Use only with the reviewed CLI. Database credentials stay on this PC.</p>
            {registration()}</details></article>"""
        else:
            setup = f"""<article id="register"><h2>Connect a database</h2>
            <p>Use the included shop or run <code>./dip-workspace discover</code> on this PC to find local PostgreSQL candidates. Only use synthetic data.</p>
            <p>Register an alias, copy the token and send your first sample. Database credentials stay with the agent.</p>
            {registration()}</article>"""
        setup += settings(await to_thread.run_sync(accounts.team, digest), name)
    action = '<a href="#register">Register a database ↓</a>'
    if hosted:
        action = '<a href="#register">Connect a database ↓</a>'
        if owner and not items:
            action = f"""<article class="connect"><h2>Your private Workspace is ready</h2>
            <p>Keep this name or <a href="#members">rename the Workspace in settings</a>.
            Only invite viewers who should see all database metrics.</p>
            <a class="watch" href="/download">{"Set up Windows Agent" if available else "Check installer availability"}</a>
            <a href="#register">Other setup options</a></article>"""
    return page(f"""<div class="row">@{escape(user.handle)} · {"Owner" if owner else "Viewer"}
    <form method="post" action="/logout"><button class="secondary">Sign out</button></form></div>
    <h1>{name}</h1>
    {overview(states, owner) if hosted else ""}
    {action if owner else "<p>Viewer access · An owner manages connections.</p>"}
    <div class="row"><a href="/incidents">Notification center · Incident replay</a><small>{sum(not i["closed"] and not i["acknowledged"] for i in alerts["incidents"])} awaiting attention</small></div>
    {inbox(alerts) if owner else ""}
    <div class="row"><h2 id="databases">Databases · {len(items)}</h2><a href="/">Refresh</a></div>
    {"".join(cards) or "<p>Waiting for the first database.</p>"}{setup}""")


def live(accounts: PersonalAccounts, user: Identity, digest: str) -> Response:
    """One inventory and alert snapshot per refresh, independent of fleet size."""
    items = accounts.inventory(digest)
    alerts = accounts.alerts(digest)
    now = time()
    stamp = datetime.fromtimestamp(now, UTC).strftime("%H:%M:%S UTC")
    cards = []
    for item in items:
        stream = alerts["streams"].get(str(item.id))
        if stream and stream.get("revision") != str(item.revision):
            cards.append("<p>Installation changed. Waiting for the next refresh.</p>")
            continue
        _, state, _ = connection_state(item, stream, now)
        beat = stream["beat"] if stream else None
        queue = (
            f"{beat['queued']} queued · {beat['dropped']} dropped"
            if beat
            else "Queue unknown"
        )
        cards.append(
            f'<div class="snapshot"><strong>{state}</strong> · {queue}</div>'
            + card(item, now, stream, readonly=True, weekly=True)
        )
    pending = sum(
        not i["closed"] and not i["acknowledged"] for i in alerts["incidents"]
    )
    response = page(f"""
    <div class="row"><strong>Private cloud · Live</strong><a href="/">Stop live view</a></div>
    <h1>{escape(user.organization)}</h1>
    <p>Updated {stamp} · Refreshes every 15 seconds while open</p>
    <div class="row"><h2 id="databases">Databases · {len(items)}</h2>
    <a href="/incidents">Incidents · {pending} awaiting attention</a></div>
    {"".join(cards) or '<p>Waiting for registration. <a href="/">Return to workspace</a></p>'}""")
    response.headers["Refresh"] = "15"
    return response


def connection(
    accounts: PersonalAccounts, digest: str, source, hosted: bool
) -> Response:
    """Re-read the signed-in owner's current inventory. Never accept credentials here."""
    if not accounts.owner(digest):
        return Response(status_code=403)
    item = next((i for i in accounts.inventory(digest) if i.id == source), None)
    if item is None:
        return page('<p>Installation unavailable.</p><a href="/">Workspace</a>', 404)
    stream = accounts.alerts(digest)["streams"].get(str(item.id))
    if stream and stream.get("revision") != str(item.revision):
        return page(
            '<p>Installation changed. Refresh the workspace.</p><a href="/">Workspace</a>',
            409,
        )
    prefix = "./dip-cloud" if hosted else "./dip-workspace"
    progress, state, advice = connection_state(item, stream, time())
    gap = ""
    stamp = "No usable sample yet"
    if item.slot is not None:
        stamp = datetime.fromtimestamp(item.slot, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        # A verified sample can still lack query statistics. Say so here.
        rows = accounts.series(digest, item.id, item.slot, item.slot + 1) or []
        if rows:
            seen = visibility(rows)
            engine = rows[-1]["payload"]["engine"]
            gap = notice(seen, engine)
            if seen == "restricted" and engine == "postgresql":
                gap += f"<article>{prepare(existing=True)}</article>"
    return page(f"""
    <a href="/">← Workspace</a>
    <h1>{escape(item.label)}</h1>
    <article class="connect">
    <small>Connection check · current installation</small>
    <h2 role="status">{state}</h2>
    <ol class="steps">
    {"".join(f'<li data-done="{int(i <= progress)}">{label}</li>' for i, label in enumerate(("Registered", "Heartbeat received", "Usable sample received"), 1))}
    </ol>
    <p>Last usable slot · {stamp}</p>
    <p>{advice}</p>
    <div class="row"><a href="/connection/{item.id}">Check again</a>
    <a href="/history/{item.id}">Sample history</a></div>
    </article>
    {gap}
    <article><h2>On your PC</h2>
    <p>Replace PROFILE with your local profile name.
    {'For Windows setup, open the same installer and select the original location, engine and profile, then choose Start monitoring. The commands below are for terminal installs. For the Docker shop use ./dip-shop instead, for example <code>./dip-shop verify</code>. <a href="/live">Open live dashboard</a>' if hosted else "Omit it for the default shop."}</p>
    <p><code>{prefix} verify PROFILE</code> checks the observer and TLS without uploading a sample.</p>
    <p><code>{prefix} sample PROFILE</code> sends one cycle after verification. Wait for a new 15-second window.</p>
    <p><code>{prefix} status PROFILE</code> shows local queue and delivery health.
    Start continuous collection with <code>{prefix} run PROFILE</code>.</p>
    <details><summary>Disconnect or reconnect</summary>
    <p>Stop the running Agent with Ctrl+C. Use <code>{prefix} pause PROFILE</code> to disable the profile locally.
    <code>{prefix} resume PROFILE</code> enables it without starting collection. Verify before running again.</p>
    <p>For a lost token, rotate it in Manage token and connect with a fresh profile.
    Revocation is permanent. Never reuse an old queue for a new token.</p></details>
    </article>""")


def connection_state(item, stream, now):
    progress = 3 if item.slot is not None else (2 if stream else 1)
    if not stream:
        return (
            progress,
            "Waiting for agent",
            "Use the private token on your PC. Check the receiver address and TLS.",
        )
    beat = stream["beat"]
    age = now - datetime.fromisoformat(stream["beat_at"]).timestamp()
    if beat["storage_error"]:
        return (
            progress,
            "Storage error",
            "Check the local data directory before resuming.",
        )
    if not 0 <= age <= 45:
        return (
            progress,
            "Heartbeat stale",
            "One sample does not start monitoring. Reopen the saved profile and select Start monitoring. Check the network and PC clock.",
        )
    if beat["status"] == "starting":
        return (
            progress,
            "Agent starting",
            "Wait for the first observation and check again.",
        )
    if beat["status"] != "available":
        return (
            progress,
            "Observation unavailable",
            "Run verify on the PC. It names the permission or setting to review. Do not grant admin access."
            if beat["status"] == "denied"
            else "Check the observer permissions and target TLS. Do not grant admin access.",
        )
    if beat["queued"] or beat["dropped"]:
        return (
            progress,
            "Delivery needs attention",
            "Inspect pending and dropped samples in Agent status.",
        )
    if item.slot is None:
        return (
            progress,
            "Waiting for sample",
            "A heartbeat arrived. Wait for the next 15-second window and check again.",
        )
    if not 0 <= now - item.slot <= 45 or stream.get("fresh_slot") != item.slot:
        return (
            progress,
            "Check sample freshness",
            "Check the PC clock and delivery delay. A delayed sample can appear in history.",
        )
    return (
        progress,
        "Sample verified",
        "The Workspace received a fresh observation. Start the Agent for ongoing collection.",
    )


def landing() -> Response:
    return page(f"""
    <div class="row"><strong>Private beta · Invitation only</strong><a href="/login">Sign in</a></div>
    <article class="intro">
    <h1>See what changed in your database.</h1>
    <p>Follow performance over time, investigate incidents and check delivery from a private Workspace.</p>
    <div class="row"><a class="watch" href="/signup">Join with a code</a>
    <a rel="noreferrer" href="https://{DEMO_HOST}/">Public synthetic demo ↗</a></div>
    </article>
    <h2>How it works</h2>
    <ol class="steps"><li><strong>Join</strong><br>Use an owner code or accept a viewer invitation.</li>
    <li><strong>Connect</strong><br>Owners run the Agent beside an isolated test database. Credentials stay on the PC.</li>
    <li><strong>Verify</strong><br>Check the first sample, then start monitoring when ready.</li></ol>
    <article><h2>Features</h2>
    <p>Review PostgreSQL 16–18 health, sessions and lock waits when permissions allow.
    Explore query performance, incident history and weekly evidence for supported sources, including MySQL 8.4.</p>
    <p>Windows x64 setup requires a signed release. Sign in as an owner for download availability.</p>
    <a rel="noreferrer" href="https://github.com/jiminRolandSong/DIP/blob/main/docs/M29_11_DESKTOP.md">Agent setup guide ↗</a></article>""")


def sql_block(title: str, *names: str) -> str:
    """Reviewed files shown for copying. The Workspace never runs them."""
    text = "\n".join(Path(__file__).with_name(n).read_text() for n in names)
    return f"""<details><summary>{title}</summary>
    <textarea readonly rows="12" spellcheck="false" aria-label="{title}">{escape(text)}</textarea></details>"""


def prepare(existing: bool = False) -> str:
    """One paste for the database owner. Passwords never belong on this page."""
    if existing:
        steps = """<p>Run this once as a database admin in the observed database. It adds three read-only
        functions that return numbers and never SQL text. The next sample uses them. No Agent restart is needed.</p>"""
        install = sql_block("SQL · Show query statistics", "observer-functions.sql")
    else:
        steps = """<p>Copy everything and run it once as a database admin in the PostgreSQL 16–18 database you want to observe.
        It creates a read-only login named observer and three functions that return numbers, never SQL text.
        Then set a password for observer. In psql use <code>\\password observer</code>, which keeps it out of server logs.
        Enter that password only in the Agent.</p>"""
        install = sql_block(
            "SQL · Prepare PostgreSQL", "observer.sql", "observer-functions.sql"
        )
    return f"""<section class="prepare">{steps}{install}
    <p>Query analysis also needs <code>pg_stat_statements</code>. Many managed services load it already. Otherwise add it to
    <code>shared_preload_libraries</code> and restart PostgreSQL once. You can connect first and do this later.</p>
    {sql_block("SQL · Remove everything again", "observer-remove.sql")}</section>"""


def registration(digest: str | None = None) -> str:
    confirmation = (
        f'<label><input type="checkbox" name="release" value="{digest}" required> '
        "I verified the publisher and Workspace address and Test connection passed.</label>"
        if digest
        else ""
    )
    return f"""{prepare()}<form method="post" action="/installations">
    <label>Database alias<input name="label" pattern="[A-Za-z0-9][A-Za-z0-9_\\-]{{0,47}}" placeholder="shop" required></label>
    {confirmation}
    <button name="action" value="{"windows" if digest else "register"}">Register database</button></form>"""


def download_guide(release: tuple[str, bytes] | None) -> Response:
    package = (
        f'<a class="watch" href="/download/DIP-Setup.exe" download>Download for Windows x64</a>'
        f"<p>SHA-256 <code>{release[0]}</code></p>"
        if release
        else '<p role="status">Signed download unavailable. Wait for an approved release.</p>'
    )
    if not release:
        return page(f"""<a href="/">← Workspace</a><h1>Set up your Agent</h1>
        <article>{package}<p>No Windows token is needed yet. Do not use an installer from the public demo.</p>
        <a href="/download">Check again</a> · <a href="/#databases">Check existing connections</a></article>""")
    return page(f"""
    <a href="/">← Workspace</a>
    <h1>Set up your Agent</h1>
    <article class="connect"><h2>1 · Verify the package</h2>
    {package}
    <p>Compare the checksum with <code>Get-FileHash .\\DIP-Setup.exe</code>.
    Verify the Windows signature and expected publisher independently before opening.
    Stop if the Workspace address differs.</p>
    <details><summary>Manual update</summary>
    <p>Stop monitoring. Download the replacement here and verify its new SHA-256 and
    Authenticode publisher before opening it. Keep the previous verified package.
    Select the same location, engine and profile and choose Start monitoring.
    Do not register the profile again. Check the latest sample before retiring the old package.</p></details></article>
    <article><h2>2 · Test locally</h2>
    <p>Use an isolated synthetic PostgreSQL 16–18 or MySQL 8.4 target with a restricted observer and TLS for localhost.</p>
    <ul><li>Windows · Enter the local port and choose Browse to select the public CA file.</li>
    <li>Ubuntu 24.04 on WSL2 · Enter the port inside Ubuntu and an absolute Linux CA path. Browse is disabled.</li>
    <li>Docker Desktop · Use a port published only on 127.0.0.1 and Browse for the public CA on Windows.</li></ul>
    <p>Check port gives a listener hint only. Test connection must pass again after edits. Use a public PEM CA, never a private key.
    Ask your DBA for a dedicated observer without admin rights. PostgreSQL requires read-only defaults and
    restricted inherited privileges. MySQL requires TLS and limited Performance Schema column grants.</p></article>
    <article><h2>3 · Register this Agent</h2>
    <p>Use a non-sensitive alias. Never enter a host, database password or token here.</p>
    <details lang="ko"><summary>한국어 설치 및 복구 안내</summary>
    <p>DB 위치를 먼저 선택하세요. Windows와 Docker Desktop은 찾기로 공개 CA를 선택하고,
    WSL2는 Ubuntu 내부의 절대 경로를 입력하세요. Docker 포트는 127.0.0.1에만 공개하세요.</p>
    <p>관리자 계정을 사용하지 마세요. PostgreSQL은 읽기 전용 관측 계정,
    MySQL은 필요한 Performance Schema 열만 허용하세요. TLS 오류가 나면
    CA와 인증서의 localhost 이름을 확인하세요. 인증서 검증을 끄지 마세요.</p>
    <p>연결 테스트 후 아래에 별칭을 등록하세요. 설치 토큰은 Agent에만 입력하세요.
    설치 및 연결 후 Check first sample에서 수신을 확인하고 모니터링 시작을 누르세요.
    수신 실패 시 같은 위치와 DB 종류, 프로필을 선택해 다시 시작하세요.
    모니터링 중지는 프로필을 유지합니다. 접근을 차단하려면 Workspace에서 토큰을 폐기하세요.</p></details>
    {registration(release[0])}</article>
    <article><h2>4 · Confirm delivery</h2>
    <p>Register a new alias once. Enter the token shown once in the installer and confirm Install and connect.
    Choose Check first sample in the browser. After Sample verified, Start monitoring keeps sending while the window stays open.
    Stop monitoring keeps the profile. To resume, select the same location, engine and profile.
    To permanently block delivery, revoke the token in the Workspace.</p>
    <a href="/#databases">Check existing connections</a></article>""")


def overview(states: list[str], owner: bool) -> str:
    verified = states.count("Sample verified")
    waiting = states.count("Waiting for agent")
    controls = (
        '<a href="/download">Download Agent</a><a href="#members">Team &amp; settings</a>'
        if owner
        else ""
    )
    return f"""<nav class="links" aria-label="Workspace"><a href="#databases">Databases &amp; Agents</a>
    <a href="/live">Live dashboard</a><a href="/incidents">Incidents</a>{controls}</nav>
    <dl class="health"><div><dt>Fresh &amp; verified</dt><dd>{verified}</dd></div>
    <div><dt>Waiting for Agent</dt><dd>{waiting}</dd></div>
    <div><dt>Needs checking</dt><dd>{len(states) - verified - waiting}</dd></div></dl>"""
