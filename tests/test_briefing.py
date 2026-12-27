import json
import re
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from dip import briefing
from dip.adapters import external_ai as ai
from dip.adapters.personal import PersonalAccounts
from dip.tenants import COOKIE, HOST, workspace_app


def sample():
    return {
        "start": 1800000000,
        "end": 1800604755,
        "label": "<private>",
        "days": [
            {
                "samples": 100,
                "available": 99,
                "incidents": 2,
                "recovered": 1,
                "connections": 11,
                "waiting": 2,
                "full_slots": 8,
            }
            for _ in range(7)
        ],
    }


def test_rollup():
    data = sample()
    result = briefing.weekly(data)
    assert result["expected"] == 40317 and result["missing"] == 39617
    assert result["totals"]["incidents"] == 14 and result["totals"]["waiting"] == 14
    assert sum(day["expected"] for day in result["days"]) == result["expected"]
    html = briefing.render(result, "shop")
    assert "&lt;private&gt;" in html and "<private>" not in html
    for d in data["days"]:
        d.update(samples=0, available=0, waiting=0, full_slots=0)
    assert not briefing.weekly(data)["insight"]["facts"]


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("DIP_AI_PROVIDER", "openai")
    monkeypatch.setenv("DIP_AI_KEY", "synthetic-only")
    monkeypatch.delenv("DIP_AI_KEY_FILE", raising=False)
    transport = Mock()
    monkeypatch.setattr(ai, "HTTPSConnection", transport)
    response = transport.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps(
        {"choices": [{"finish_reason": "stop", "message": {"content": "B2"}}]}
    ).encode()
    return transport


@pytest.fixture
def workspace(api):
    app = workspace_app(invited=True, host=HOST)
    accounts = Mock(spec=PersonalAccounts)
    accounts.owner.return_value = True
    accounts.weekly.return_value = sample()
    app.state.accounts = accounts
    client = TestClient(
        app, base_url="https://" + HOST, headers={"Origin": "https://" + HOST}
    )
    client.cookies.set(COOKIE, "z" * 43)
    return client, accounts


def consent(client):
    html = client.get(f"/weekly/{uuid4()}").text
    return {
        "ticket": re.search('name="ticket" value="([^"]+)"', html)[1],
        "consent": "once",
    }


def test_exact_consent_and_minimization(api, workspace):
    client, _accounts = workspace
    form = consent(client)
    assert client.post("/review", data={"ticket": form["ticket"]}).status_code == 409
    assert (
        client.post(
            "/review", data=form, headers={"Origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    assert client.post("/review", data=form | {"prompt": "custom"}).status_code == 409
    api.assert_not_called()
    result = client.post("/review", data=form)
    assert "Selected evidence" in result.text and "connection peaks" in result.text
    assert client.post("/review", data=form).status_code == 409
    api.assert_called_once_with("api.openai.com", timeout=5)
    method, path, body, headers = api.return_value.request.call_args.args
    assert method == "POST" and path == "/v1/chat/completions"
    assert headers["Authorization"] == "Bearer synthetic-only"
    assert json.loads(body)["messages"][0]["content"] == ai.prompt_for(
        briefing.weekly(sample())["insight"]
    )
    assert not any(
        x in body for x in ["private", "synthetic-only", "1800000000", form["ticket"]]
    )


@pytest.mark.parametrize(
    "case",
    ["changed", "expired", "disabled", "viewer", "session", "revoked", "provider"],
)
def test_invalid_consent(case, api, workspace, monkeypatch):
    client, accounts = workspace
    form = consent(client)
    if case == "changed":
        accounts.weekly.return_value["days"][0]["available"] = 0
    elif case == "expired":
        monkeypatch.setattr(ai, "monotonic", lambda: float("inf"))
    elif case == "disabled":
        monkeypatch.delenv("DIP_AI_PROVIDER")
        assert "External AI is off" in client.get(f"/weekly/{uuid4()}").text
    elif case == "viewer":
        accounts.owner.return_value = False
        assert 'name="ticket"' not in client.get(f"/weekly/{uuid4()}").text
    elif case == "session":
        client.cookies.set(COOKIE, "a" * 43)
    elif case == "provider":
        monkeypatch.setenv("DIP_AI_PROVIDER", "gemini")
    else:
        accounts.weekly.return_value = None
    assert client.post("/review", data=form).status_code in (403, 409)
    api.assert_not_called()


@pytest.mark.parametrize(
    "bad",
    [
        b"{}",
        b"X" * 16385,
        b'{"choices":[{"finish_reason":"stop","message":{"content":"<script>"}}]}',
        TimeoutError(),
    ],
)
def test_rules_on_failure(bad, workspace, api):
    client, _ = workspace
    response = api.return_value.getresponse.return_value
    if isinstance(bad, Exception):
        response.read.side_effect = bad
    else:
        response.read.return_value = bad
    html = client.post("/review", data=consent(client)).text
    assert "verified rules" in html and "<script>" not in html
    api.return_value.request.assert_called_once()


def test_gemini_incident(api, workspace, monkeypatch):
    _client, accounts = workspace
    monkeypatch.setenv("DIP_AI_PROVIDER", "gemini")
    response = api.return_value.getresponse.return_value
    response.read.return_value = (
        b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"A1"}]}}]}'
    )
    report = {
        "rule": "contention",
        "change_pct": -85.0,
        "label": "private",
        "items": [
            {
                "phase": "during",
                "slot": 12345,
                "session": {"quality": "visible"},
                "waiters": 99,
            }
        ],
    }
    accounts.incident.return_value = ("source", report)
    info = briefing.explain(report)
    assert len(info["facts"]) == 1
    html = ai.preview("digest", ("incident", uuid4(), "onset"), info)
    ticket = re.search('name="ticket" value="([^"]+)"', html)[1]
    result = ai.review(
        accounts, "digest", {"ticket": ticket, "consent": "once"}, 1800000000
    )
    assert "gemini" in result and "Selected evidence" in result
    api.assert_called_once_with("generativelanguage.googleapis.com", timeout=5)
    _, path, body, headers = api.return_value.request.call_args.args
    assert (
        path.endswith(":generateContent")
        and headers["x-goog-api-key"] == "synthetic-only"
    )
    assert "99" not in body and "12345" not in body and "private" not in body
