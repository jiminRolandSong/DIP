"""Synthetic, labelled incidents across the agent and workspace boundary."""

import json
import secrets
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from dip import copilot
from dip.adapters.base import Group, Snapshot
from dip.agent import project
from dip.performance import analyze
from dip.query_advisor import TOPICS, advise
from dip.query_view import dashboard, notice
from dip.telemetry import Sample

END = 1800000000


def incident(ms=10, calls=10, locks=0, mysql=False):
    epoch, token = uuid4(), secrets.token_urlsafe(32)
    marker = datetime.fromtimestamp(END - 3600, UTC)
    rows = []
    for i in range(25):
        slot = END - (24 - i) * 15
        count = min(i, 20) * 10
        extra = max(0, i - 20) * calls
        lock = int(i > 24 - locks)
        groups = (
            Group(
                "synthetic-digest",
                count + extra,
                count * 10 + extra * ms,
                None if mysql else lock,
            ),
            Group("control", i * 10, i * 20, None if mysql else 0),
        )
        snap = Snapshot(
            datetime.fromtimestamp(slot, UTC),
            marker,
            marker,
            i,
            0,
            None if mysql else 3,
            None if mysql else lock,
            "unsupported" if mysql else "available",
            "available",
            groups,
            0,
            marker,
        )
        q = project(snap, token, "synthetic-source")
        wire = Sample(
            version=2,
            engine="mysql" if mysql else "postgresql",
            event_id=uuid4(),
            epoch=epoch,
            sequence=i,
            observed=slot,
            tick=i * 15,
            status="available",
            commits=i,
            rollbacks=0,
            restart=1,
            scope="server" if mysql else "database",
            target_time=slot,
            activity=snap.activity,
            active=snap.active,
            waits=snap.waits,
            queries=q,
        ).model_dump_json()
        assert "synthetic" not in wire and token not in wire
        rows.append(
            {
                "slot": slot,
                "payload": Sample.model_validate_json(wire).model_dump(mode="json"),
            }
        )
    return rows


@pytest.mark.parametrize(
    ("ms", "calls", "locks", "mysql", "expected"),
    [
        (10, 10, 0, False, []),
        (19, 10, 2, False, []),
        (20, 10, 1, False, ["slowdown"]),
        (20, 10, 2, False, ["slowdown", "possible_lock_contention"]),
        (10, 20, 0, False, ["volume"]),
        (10, 19, 0, False, []),
        (40, 4, 3, False, []),
        (40, 10, 0, True, ["slowdown"]),
        (10, 22, 0, True, ["volume"]),
    ],
)
def test_diagnosis(ms, calls, locks, mysql, expected, monkeypatch):
    monkeypatch.delenv("DIP_COPILOT", raising=False)
    rows = incident(ms, calls, locks, mysql)
    report = analyze(rows, END)
    assert [f["code"] for f in report["findings"]] == expected
    assert (
        report["ranking"][0]["current"]["execution_ms_per_s"]
        >= report["ranking"][-1]["current"]["execution_ms_per_s"]
    )
    answer = advise(report, "investigate")
    assert answer.get("code") == (expected[-1] if expected else None)
    if expected:
        assert answer["samples"] == [r["payload"]["event_id"] for r in rows]
    if mysql:
        assert advise(report, "locks")["source"] == "insufficient"


@pytest.mark.parametrize(
    "fault",
    [
        "gap",
        "skew",
        "restart",
        "evictions",
        "legacy",
        "reset",
        "clock",
        "stale",
        "denied",
    ],
)
def test_abstention(fault, monkeypatch):
    rows = incident(50)
    p = rows[12]["payload"]
    q = p["queries"]
    if fault == "gap":
        rows.pop(12)
    elif fault == "skew":
        p["target_time"] += 6
    elif fault == "restart":
        p["restart"] += 1
    elif fault == "evictions":
        q["evictions"] = 1
    elif fault == "legacy":
        p.pop("queries")
    elif fault == "reset":
        q["reset_us"] += 1
    elif fault == "clock":
        p["tick"] += 7
    elif fault == "denied":
        q.update(status="restricted", groups=[])
    monkeypatch.setattr(
        "dip.query_advisor.rank", lambda *a, **kw: pytest.fail("unexpected inference")
    )
    report = analyze(rows, END, stale=fault == "stale")
    assert not report["ranking"] and not report["findings"]
    assert advise(report, "investigate")["source"] == "insufficient"


def test_partial_list_still_diagnoses_and_says_so():
    rows = incident(50)
    for row in rows:
        row["payload"]["queries"]["truncated"] = True
    report = analyze(rows, END)
    assert [f["code"] for f in report["findings"]] == ["slowdown"]
    assert report["visibility"] == "partial"


@pytest.mark.parametrize(
    ("status", "queries", "state", "text"),
    [
        ("available", {"status": "restricted", "groups": []}, "restricted", "hidden"),
        ("available", {"status": "absent", "groups": []}, "absent", "not installed"),
        ("available", {"status": "denied", "groups": []}, "denied", "refused"),
        ("available", {"status": "unsupported", "groups": []}, "unsupported", "off"),
        ("available", {"status": "timeout", "groups": []}, "timeout", "timed out"),
        ("available", {"groups": []}, "empty", "No statements recorded"),
        ("available", {"truncated": True}, "partial", "heaviest"),
        ("denied", {}, "denied", "refused"),
        ("unavailable", {}, "unavailable", "could not be read"),
    ],
)
def test_every_gap_is_explained(status, queries, state, text):
    """The newest sample decides, even before a full window exists."""
    rows = incident()[-3:]
    rows[-1]["payload"]["status"] = status
    rows[-1]["payload"]["queries"].update(queries)
    report = analyze(rows, END)
    report["copilot"] = advise(report, "investigate")
    assert report["visibility"] == state
    assert text in dashboard(uuid4(), report, "investigate").split("query-grid")[0]


def test_complete_view_has_no_notice():
    for rows in ([], incident()):
        report = analyze(rows, END)
        assert not notice(report["visibility"], report["engine"])
    assert "setup guide" in notice("restricted", "mysql")


def test_setup_sql_is_shown_for_copying_only():
    from dip.personal import prepare

    full, existing = prepare(), prepare(existing=True)
    assert "CREATE ROLE observer" in full and "CREATE ROLE observer" not in existing
    for page in (full, existing):
        assert "dip.activity_v1" in page and "DROP ROLE observer" in page
        assert "<form" not in page and "<input" not in page
        # Pasted into any SQL client, so no psql commands outside comments.
        code = [line for line in page.splitlines() if line.startswith("\\")]
        assert not code


def test_model_boundary(monkeypatch):
    monkeypatch.setenv("DIP_COPILOT", "1")
    mock = MagicMock()
    monkeypatch.setattr(copilot, "HTTPConnection", mock)
    report = analyze(incident(50, locks=3), END)
    for output in [b'{"content":"B"}', b'{"content":"invented diagnosis"}', b"bad"]:
        response = mock.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = output
        answer = advise(report, "locks")
        assert answer["code"] == "possible_lock_contention"
        assert answer["source"] == (
            "local_model" if output == b'{"content":"B"}' else "rules"
        )
        body = mock.return_value.request.call_args.args[2]
        assert answer["group"] not in body and all(
            s not in body for s in answer["samples"]
        )
        assert all(
            choice in json.loads(body)["prompt"] for choice in answer["observations"]
        )


def test_query_integrity():
    p = incident()[0]["payload"]
    groups = p["queries"]["groups"]
    assert (
        groups[0]["group"] != incident()[0]["payload"]["queries"]["groups"][0]["group"]
    )
    for bad in [
        [groups[0]] * 2,
        [groups[0] | {"text": "raw"}],
        [groups[0] | {"locks": 2}],
        [groups[0] | {"group": str(uuid4())} for _ in range(101)],
    ]:
        with pytest.raises(ValidationError):
            Sample.model_validate_json(
                json.dumps(p | {"queries": p["queries"] | {"groups": bad}})
            )


def test_live_model(monkeypatch):
    import os

    if os.getenv("DIP_MODEL_TEST") != "1":
        pytest.skip("Requires isolated model fixture in lab/query-model.sh")
    correct = 0
    accepted = 0
    cases = [
        ("latency", 25, 10, 0, False, "slowdown", "Mean"),
        ("latency", 70, 9, 0, True, "slowdown", "Mean"),
        ("locks", 32, 10, 2, False, "possible_lock_contention", "Lock"),
        ("locks", 60, 12, 4, False, "possible_lock_contention", "Lock"),
        ("volume", 10, 21, 0, True, "volume", "Call"),
        ("volume", 11, 32, 0, False, "volume", "Call"),
    ]
    for topic, ms, calls, locks, mysql, code, first in cases:
        report = analyze(incident(ms, calls, locks, mysql), END)
        answer = advise(report, topic)
        accepted += answer["source"] == "local_model"
        with monkeypatch.context() as patch:
            patch.delenv("DIP_COPILOT")
            reference = advise(report, topic)
        assert answer["code"] == code
        assert sorted(answer["observations"]) == sorted(reference["observations"])
        assert answer["samples"] == reference["samples"]
        assert answer["observations"][0].startswith(first)
        for options in [reference["observations"], reference["observations"][::-1]]:
            selection = copilot.rank(TOPICS[topic], options, workspace=True)
            assert selection is not None
            correct += options[selection].startswith(first)
    print(
        f"Raw model, both orders: {correct}/{2 * len(cases)}. Accepted: {accepted}/{len(cases)}"
    )
