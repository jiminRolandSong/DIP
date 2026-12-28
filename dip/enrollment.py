"""Owner-only installation forms. No target connection settings enter this process."""

import re
import secrets
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from time import time
from uuid import UUID

from anyio import to_thread
from fastapi import Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from dip.adapters.accounts import Accounts, Identity, Installation
from dip.adapters.personal import PersonalAccounts
from dip.alerts import inbox, policy
from dip.portal import fingerprint


def page(content: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(
        Path(__file__)
        .with_name("accounts.html")
        .read_text()
        .replace("<!--panel-->", content),
        status,
    )


def card(
    item: Installation,
    now: float,
    stream: dict | None = None,
    *,
    readonly: bool = False,
    weekly: bool = False,
) -> str:
    state = "Waiting for agent"
    details = "Start the agent using the latest token, then refresh."
    if item.slot is not None:
        state = "Recent" if now - item.slot <= 45 else "Stale"
        captured = datetime.fromtimestamp(item.slot, UTC).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        details = f"""{"MySQL · Explicit commands" if stream and stream["beat"]["engine"] == "mysql" else "PostgreSQL · Transaction totals"} · {item.commits:,} commits · {item.rollbacks:,} rollbacks<br>
          Sample window starting {captured}"""
    header = f"""<article class="installation">
       <span class="signal" data-state="{state}">{state}</span>
       <h3>{escape(item.label)}</h3>
       <p>{details}</p>
       """
    if not stream or stream["beat"]["engine"] == "postgresql":
        header += f'<p><a href="/health/{item.id}">Database health →</a> · <a href="/sessions/{item.id}">Sessions &amp; locks →</a></p>'
    if weekly:
        header += f'<p><a href="/weekly/{item.id}">Weekly report →</a></p>'
    if weekly and not readonly:
        header += f'<p><a href="/connection/{item.id}">Check connection →</a></p>'
    if readonly:
        return (
            header
            + f'<a href="/history/{item.id}">Sample history</a> · <a href="/copilot/{item.id}">Query performance</a></article>'
        )
    return (
        header
        + f"""{policy(item, stream)}
       <details><summary>Manage token</summary>
       <form action="/installations" method="post">
         <input type="hidden" name="installation" value="{item.id}">
         <input type="hidden" name="revision" value="{item.revision}">
         <p>Rotation stops the old token immediately. Revoking disconnects this installation permanently.</p>
         <label><input type="checkbox" required> I understand this stops the current agent.</label>
         <button name="action" value="rotate">Rotate token</button>
         <button class="disconnect" name="action" value="revoke">Revoke access</button>
       </form></details>
    </article>"""
    )


def workspace(user: Identity, items: list[Installation], alerts: dict) -> HTMLResponse:
    now = time()
    cards = "".join(
        card(item, now, alerts["streams"].get(str(item.id))) for item in items
    )
    return page(f"""
        <h1>{escape(user.organization)}</h1>
        <p>@{escape(user.handle)} · Owner</p>
        {inbox(alerts)}
        <div class="fleet">
          <h2>Databases · {len(items)}</h2><a href="/">Refresh</a>
        </div>
        {cards or "<p>No databases connected</p>"}
        <form method="post" action="/installations">
          <label>Database alias<input name="label" placeholder="orders-lab" maxlength="48"
             pattern="[A-Za-z0-9][A-Za-z0-9_\\-]{{0,47}}" required></label>
          <small>Use letters, digits, hyphens or underscores. Keep the host and password on the agent.</small>
          <button name="action" value="register">Register database</button>
        </form>
        <form method="post" action="/logout"><button class="secondary">Sign out</button></form>
    """)


async def manage(r: Request, digest: str, values: dict[str, str]) -> Response:
    accounts: Accounts = r.app.state.accounts
    action = values.get("action")
    label = values.get("label")
    installation = revision = None
    if action == "register" and set(values) == {"action", "label"}:
        if not label or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,47}", label):
            return page(
                '<p role="alert">Invalid alias. Start with a letter or digit.</p><a href="/">Return to workspace</a>',
                400,
            )
    elif action in ("rotate", "revoke") and set(values) == {
        "action",
        "installation",
        "revision",
    }:
        try:
            installation = UUID(values["installation"])
            revision = UUID(values["revision"])
        except ValueError:
            return Response(status_code=400)
    else:
        return Response(status_code=400)

    token = None if action == "revoke" else secrets.token_urlsafe(32)
    result = await to_thread.run_sync(
        accounts.manage,
        digest,
        action,
        label,
        installation,
        revision,
        fingerprint(token) if token else None,
    )
    if result is None:
        message = (
            "Choose an unused alias or check the 100 installation limit."
            if action == "register"
            else "Installation unavailable or already changed."
        )
        return page(
            f'<p role="alert">{message}</p><a href="/">Refresh workspace</a>', 409
        )
    if not token:
        return RedirectResponse("/", 303)
    if getattr(r.app.state, "relay", None) is not None:
        host = escape(r.app.state.authority)
        return page(f"""
        <h1>Connect your shop</h1>
        <p>On the PC running Docker, open the DIP checkout and run <code>./dip-shop start</code>.</p>
        <p>Confirm the address matches this site before entering your one-time display token.</p>
        <code>./dip-shop connect https://{host}</code>
        <label>Installation token<input readonly autocomplete="off" spellcheck="false" value="{token}"></label>
        <p>Paste only at the hidden prompt. Check the first sample, then use <code>./dip-shop run</code>.
        For rotation append a fresh profile name to both commands. Stop the old agent first.</p>
        <a href="/connection/{result}">Check first sample →</a>""")
    if isinstance(accounts, PersonalAccounts):
        return page(f"""
        <h1>Connect your agent</h1>
        <p>Copy this installation token now. Rotate it if lost. Keep it private.</p>
        <label>Installation token<input readonly autocomplete="off" spellcheck="false" value="{token}"></label>
        <h2>Choose a local target</h2>
        <p>For a separate synthetic PostgreSQL instance, use <code>./dip-workspace attach lab1</code>.
        Verify the port, database, dedicated observer and certificate on your PC. Never enter database credentials in this page.</p>
        <h3>Or use the included shop</h3>
        <ol><li>Open a second terminal in DIP and run <code>./dip-workspace connect</code>.</li>
        <li>Paste the token at the hidden prompt to send one sample from the local shop.
        For a new profile after rotation use <code>./dip-workspace connect shop2</code>.</li>
        <li>Check for Recent below, then run <code>./dip-workspace run</code> with the same profile name for ongoing samples.</li></ol>
        <a href="/connection/{result}">Check first sample →</a>""")
    return page(f"""
        <h1>Agent token</h1>
        <p>Installation {result}</p>
        <p>Save this token now. Once you leave, you’ll need to rotate it to get a new one.</p>
        <label>Installation token<input readonly autocomplete="off" spellcheck="false" value="{token}"></label>
        <ol>
          <li>In the interactive lab, paste this token at the hidden terminal prompt.</li>
          <li>For continuous sampling, set <code>DIP_AGENT_TOKEN</code> in the configured lab agent’s secret environment.</li>
          <li>Return and refresh after the first 15-second sample.</li>
        </ol>
        <a href="/">Return to workspace</a>
    """)
