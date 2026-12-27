"""Workspace alert forms and inbox. Times are server UTC."""

import asyncio
import logging
import time
from datetime import UTC, datetime
from html import escape
from uuid import UUID

import sqlalchemy as sa
from anyio import to_thread
from fastapi import Response
from fastapi.responses import RedirectResponse

from dip.adapters.accounts import Accounts, Installation

RULES = {
    "signal": "Agent signal lost",
    "observation": "Database observation failed",
    "delivery": "Delivery delayed",
    "contention": "Sustained lock waits",
}


async def worker(accounts: Accounts) -> None:
    while True:
        try:
            await to_thread.run_sync(accounts.evaluate)
        except sa.exc.SQLAlchemyError:
            logging.getLogger("uvicorn.error").warning("Alert evaluation unavailable")
        await asyncio.sleep(15)


async def configure(accounts: Accounts, digest: str, form: dict[str, str]) -> Response:
    keys = {"source", "revision", "action"}
    action = form.get("action")
    ack = action == "ack"
    if action not in {"ack", "enable", "disable", "mute"} or set(form) != keys | (
        {"incident"} if ack else {"threshold", "failures", "version"}
    ):
        return Response(status_code=400)
    try:
        args = {
            "source": UUID(form["source"]),
            "revision": UUID(form["revision"]),
            "action": action,
            "incident": UUID(form["incident"]) if ack else None,
            "threshold": int(form.get("threshold", "60")),
            "failures": int(form.get("failures", "3")),
            "version": int(form.get("version", "1")),
        }
        if not (
            45 <= args["threshold"] <= 3600
            and 2 <= args["failures"] <= 20
            and 1 <= args["version"] <= 2147483647
        ):
            return Response(status_code=400)
    except ValueError:
        return Response(status_code=400)
    if not await to_thread.run_sync(accounts.configure, digest, args):
        return Response("Unavailable or already changed. Refresh the workspace.", 409)
    return RedirectResponse("/", 303)


def hidden(source, revision) -> str:
    return f'<input type="hidden" name="source" value="{source}"><input type="hidden" name="revision" value="{revision}">'


def policy(item: Installation, state: dict | None) -> str:
    if not state:
        return "<p>Heartbeat unavailable · Waiting for v2</p>"
    beat = state["beat"]
    mode = "Enabled" if state["enabled"] else "Disabled"
    if (
        state["muted_until"]
        and datetime.fromisoformat(state["muted_until"]).timestamp() > time.time()
    ):
        mode = "Muted until " + state["muted_until"][:16].replace("T", " ") + " UTC"
    return f"""<p>Last heartbeat · {state["beat_at"][:19].replace("T", " ")} UTC<br>
      Observation · {escape(beat["status"])}<br>
      Queue · {beat["queued"]} pending · {beat["dropped"]} dropped
      {"· Storage failure" if beat["storage_error"] else ""}</p>
      <a href="/copilot/{item.id}">Query performance</a> · <a href="/history/{item.id}">Sample history</a> · <a href="/api/v2/installations/{item.id}/metrics">JSON</a>
      <details><summary>Alert policy · {mode}</summary>
      <form method="post" action="/alerts">{hidden(item.id, item.revision)}
      <input type="hidden" name="version" value="{state["policy_version"]}">
      <label>Signal and delivery timeout (seconds)
      <input name="threshold" type="number" min="45" max="3600" value="{state["threshold"]}" required></label>
      <label>Consecutive failed polls
      <input name="failures" type="number" min="2" max="20" value="{state["fail_limit"]}" required></label>
      <button name="action" value="enable">Save and enable</button>
      <button name="action" value="mute" class="secondary">Mute for one hour</button>
      <button name="action" value="disable" class="disconnect">Disable alerts</button>
      </form></details>"""


def inbox(data: dict) -> str:
    cards = []
    for event in data["incidents"]:
        if event["closed"]:
            continue
        action = (
            "Acknowledged"
            if event["acknowledged"]
            else f"""<form method="post" action="/alerts">
          {hidden(event["source"], event["revision"])}
          <input type="hidden" name="incident" value="{event["id"]}">
          <button name="action" value="ack">Acknowledge</button></form>"""
        )
        polls = (
            f" · {event['evidence']['failures']} failed polls"
            if "failures" in event["evidence"]
            else ""
        )
        cards.append(f"""<article class="installation"><span class="signal">{RULES[event["rule"]]}</span>
          <h3>{escape(event["label"])}</h3>
          <p>{escape(event["evidence"]["reason"])}{polls}</p>
          <p>Opened {event["opened"][:19].replace("T", " ")} UTC</p>{action}</article>""")
    items = "".join(
        f"""<li><b>{escape(n["label"])} · {n["transition"]}</b><br>
       {RULES[n["rule"]]} · {n["delivered"][:19].replace("T", " ")} UTC</li>"""
        for n in data["inbox"]
    )
    return f"""<h2>Open incidents · {len(cards)}</h2>{"".join(cards)}
        <details><summary>Alert inbox · {len(data["inbox"])}</summary>
        <ol>{items or "<li>No notifications yet</li>"}</ol></details>"""


def timeline(rows: list[dict]) -> str:
    """Recent UTC slots. A missing or invalid delta stays visibly unknown."""

    def rate(value: float | None) -> str:
        return "—" if value is None else f"{value:,.2f}"

    lines = []
    for row in reversed(rows):
        at = datetime.fromtimestamp(row["slot"], UTC).strftime("%H:%M:%S")
        reason = escape(row["rate_reason"] or "valid")
        lines.append(f"""<tr><td>{at}</td><td>{rate(row["commits_per_s"])}</td>
        <td>{rate(row["rollbacks_per_s"])}</td><td>{reason}</td></tr>""")
    return f"""<h1>Sample history</h1>
        <p>{"MySQL · Explicit commands" if rows and rows[-1]["payload"]["engine"] == "mysql" else "Transaction counters"} · Last hour · UTC · {len(rows)} samples</p>
        <a href="/">Return to workspace</a>
        <p>Rates use adjacent, comparable samples. A dash means no valid rate.</p>
        <div class="sample-history"><table><thead><tr><th>Time</th><th>Commits/s</th>
        <th>Rollbacks/s</th><th>Quality</th></tr></thead><tbody>{"".join(lines)}</tbody></table></div>"""
