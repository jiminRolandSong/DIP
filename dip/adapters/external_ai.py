"""Opt-in HTTPS only. No redirects, custom URLs, tools, retries or free-form output."""

import hashlib
import json
import os
import secrets
from html import escape
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import monotonic

from dip import briefing

PROVIDERS = {
    "openai": ("api.openai.com", "gpt-4.1-mini"),
    "gemini": ("generativelanguage.googleapis.com", "gemini-2.5-flash"),
}
pending = {}
guard = Lock()
capacity = BoundedSemaphore(1)


def provider():
    name = os.getenv("DIP_AI_PROVIDER")
    return (
        name
        if name in PROVIDERS
        and (os.getenv("DIP_AI_KEY_FILE") or os.getenv("DIP_AI_KEY"))
        else None
    )


def request_plan(name, prompt):
    host, model = PROVIDERS[name]
    if not capacity.acquire(blocking=False):
        return None
    client = None
    try:
        client = HTTPSConnection(host, timeout=5)
        path = os.getenv("DIP_AI_KEY_FILE")
        key = Path(path).read_text().strip() if path else os.environ["DIP_AI_KEY"]
        if not key or len(key) > 512 or not key.isascii() or not key.isprintable():
            return None
        headers = {"Content-Type": "application/json"}
        if name == "openai":
            url = "/v1/chat/completions"
            headers["Authorization"] = "Bearer " + key
            body = {
                "model": model,
                "store": False,
                "max_completion_tokens": 12,
                "messages": [{"role": "user", "content": prompt}],
            }
        else:
            url = f"/v1beta/models/{model}:generateContent"
            headers["x-goog-api-key"] = key
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "maxOutputTokens": 12,
                    "thinkingConfig": {"thinkingBudget": 0},
                },
            }
        client.request("POST", url, json.dumps(body), headers)
        response = client.getresponse()
        if response.status != 200:
            return None
        raw = response.read(16385)
        if len(raw) > 16384:
            return None
        result = json.loads(raw)
        if name == "openai":
            choice = result["choices"][0]
            if choice["finish_reason"] != "stop":
                return None
            answer = choice["message"]["content"]
        else:
            choice = result["candidates"][0]
            if choice["finishReason"] != "STOP":
                return None
            answer = choice["content"]["parts"][0]["text"]
        if isinstance(answer, str) and answer.strip() in ("A1", "A2", "B1", "B2"):
            return answer.strip()
    except (
        OSError,
        HTTPException,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        RecursionError,
    ):
        return None
    finally:
        capacity.release()
        if client:
            client.close()
    return None


def prompt_for(info):
    return "\n".join(
        [
            "Choose the most useful next check (A or B) and the numbered observation that best supports it. Reply only with the letter and one listed number, for example A1.",
            info["headline"],
            *(str(n) + ". " + f["text"] for n, f in enumerate(info["facts"], 1)),
            info["limit"],
            "A. " + info["check"],
            "B. " + info["second"],
        ]
    )


def preview(digest, reference, info):
    name = provider()
    if not name:
        return "<small>External AI is off. No data sent.</small>"
    if not info["facts"]:
        return "<small>Insufficient evidence for external review.</small>"
    prompt = prompt_for(info)
    ticket = secrets.token_urlsafe(32)
    with guard:
        while len(pending) >= 128:
            pending.pop(next(iter(pending)))
        pending[ticket] = (
            monotonic() + 300,
            digest,
            name,
            reference,
            hashlib.sha256(prompt.encode()).digest(),
        )
    host, model = PROVIDERS[name]
    return f"""<details><summary>Optional AI review · {model}</summary>
    <p>Only this prompt goes to {host} with the model settings. Provider retention policies and API charges may apply.</p>
    <pre class="prompt">{escape(prompt)}</pre>
    <form method="post" action="/review"><input type="hidden" name="ticket" value="{ticket}">
    <label><input type="checkbox" required name="consent" value="once"> I agree to send the displayed evidence once to {name}.</label>
    <button>Send once and prioritize a check</button></form></details>"""


def review(accounts, digest, form, now):
    if set(form) != {"consent", "ticket"} or form["consent"] != "once":
        return None
    with guard:
        record = pending.pop(form["ticket"], None)
    if not record:
        return None
    expires, session, name, (kind, key, focus), expected = record
    if session != digest or provider() != name or expires <= monotonic():
        return None
    if kind == "weekly":
        data = accounts.weekly(digest, key)
        if not data:
            return None
        info = briefing.weekly(data)["insight"]
    else:
        result = accounts.incident(digest, key, focus, now)
        if not result:
            return None
        info = briefing.explain(result[1])
    prompt = prompt_for(info)
    if (
        hashlib.sha256(prompt.encode()).digest() != expected
        or not accounts.owner(digest)
        or expires <= monotonic()
    ):
        return None
    pick = request_plan(name, prompt)
    if pick and int(pick[1]) > len(info["facts"]):
        pick = None
    action = info["second"] if pick and pick[0] == "B" else info["check"]
    support = info["facts"][int(pick[1]) - 1] if pick else None
    mode = (
        f"{name} · AI-selected next check"
        if pick
        else "External review unavailable · verified rules"
    )
    facts = "".join(
        f"<li>{'Selected evidence · ' if f is support else ''}{escape(f['text'])}</li>"
        for f in info["facts"]
    )
    return f"""<a href="/">← Workspace</a><h1>{mode}</h1><h2>{escape(info["headline"])}</h2>
    <ul>{facts}</ul><p>{escape(info["alternative"])}</p><strong>{escape(action)}</strong>
    <p>{escape(info["limit"])}</p>"""
