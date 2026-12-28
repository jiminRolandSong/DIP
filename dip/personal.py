"""Workspace invitation and first-sample flow."""

import re
import secrets
from datetime import UTC, datetime
from html import escape
from time import time

from anyio import to_thread
from fastapi import Response
from fastapi.responses import RedirectResponse

from dip.adapters.accounts import Identity
from dip.adapters.personal import PersonalAccounts
from dip.alerts import inbox
from dip.enrollment import card, page
from dip.portal import fingerprint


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
    return f"""<article><h2>Members</h2>{members}
    <p>Viewers can read all database metrics in this workspace. Disabling a viewer is permanent.</p>
    {invites}<form method="post" action="/team">
    <button name="action" value="invite">Invite viewer</button></form></article>
    <details><summary>Workspace settings</summary>
    <form method="post" action="/team"><label>Workspace name<input name="value" maxlength="64" value="{name}" required></label>
    <button name="action" value="rename">Rename</button></form></details>"""


async def dashboard(
    accounts: PersonalAccounts, user: Identity, digest: str, hosted: bool = False
) -> Response:
    owner = await to_thread.run_sync(accounts.owner, digest)
    items = await to_thread.run_sync(accounts.inventory, digest)
    name = escape(user.organization)
    alerts = await to_thread.run_sync(accounts.alerts, digest)
    now = time()
    cards = "".join(
        card(i, now, alerts["streams"].get(str(i.id)), readonly=not owner, weekly=True)
        for i in items
    )
    setup = ""
    if owner:
        guide = (
            "Private cloud beta · PostgreSQL 16–18 or MySQL 8.4. Choose Windows, WSL2 or Docker Desktop in the installer. Use an isolated synthetic database and a non-sensitive alias."
            if hosted
            else "Use the included shop or run <code>./dip-workspace discover</code> on this PC to find local PostgreSQL candidates. Only use synthetic data."
        )
        setup = (
            """<article id="register"><h2>Connect a database</h2><p>"""
            + guide
            + """</p>
        <p>Register an alias, copy the token and send your first sample.
        Database credentials stay with the agent.</p>
        <form method="post" action="/installations">
        <label>Database alias<input name="label" pattern="[A-Za-z0-9][A-Za-z0-9_\\-]{0,47}" placeholder="shop" required></label>
        <button name="action" value="register">Register database</button></form></article>"""
        )
        setup += settings(await to_thread.run_sync(accounts.team, digest), name)
    return page(f"""<div class="row">@{escape(user.handle)} · {"Owner" if owner else "Viewer"}
    <form method="post" action="/logout"><button class="secondary">Sign out</button></form></div>
    <h1>{name}</h1>
    {'<p><a class="watch" href="/live">Open live dashboard →</a></p>' if hosted else ""}
    {'<a href="#register">Register a database ↓</a>' if owner else "<p>Viewer access · An owner manages connections.</p>"}
    <div class="row"><a href="/incidents">Notification center · Incident replay</a><small>{sum(not i["closed"] and not i["acknowledged"] for i in alerts["incidents"])} awaiting attention</small></div>
    {inbox(alerts) if owner else ""}
    <div class="row"><h2>Databases · {len(items)}</h2><a href="/">Refresh</a></div>
    {cards or "<p>Waiting for the first database.</p>"}{setup}""")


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
    <div class="row"><h2>Databases · {len(items)}</h2>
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
    stamp = "No usable sample yet"
    if item.slot is not None:
        stamp = datetime.fromtimestamp(item.slot, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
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
            "Check the Agent process and network. Stored history may still be available.",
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
            "Check the observer permissions and target TLS. Do not grant admin access.",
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
