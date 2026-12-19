import pytest
from pydantic import ValidationError

from dip.plans import Measurement


@pytest.mark.parametrize(
    "extra",
    [
        {"query": "forbidden"},
        {"median_ms": float("nan")},
        {"access": "OTHER"},
        {"cost": -1},
    ],
)
def test_plan_has_no_untrusted_fields(extra: dict) -> None:
    values = {"rows": 1, "access": "ref", "cost": 1, "median_ms": 1}
    with pytest.raises(ValidationError):
        Measurement.model_validate(values | extra)


def test_model_is_constrained(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from dip import copilot

    client = MagicMock()
    monkeypatch.setattr(copilot, "HTTPConnection", lambda *a, **kw: client)
    monkeypatch.setenv("DIP_COPILOT", "1")
    response = client.getresponse.return_value
    response.status = 200
    for raw, expected in [
        (b'{"content":"B"}', 1),
        (b'{"content":"A 42"}', None),
        (b"!", None),
    ]:
        response.read.return_value = raw
        assert copilot.rank("change", ["first", "second"]) == expected
    client.request.side_effect = TimeoutError
    assert copilot.rank("change", ["first", "second"]) is None
    assert client.close.call_count == 4


def test_missing_samples_disable_inference(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime

    from dip import copilot

    monkeypatch.setattr(
        copilot, "rank", lambda *_: pytest.fail("unexpected model call")
    )
    assert copilot.explain([], datetime.now(UTC), "change").source == "insufficient"


def test_user_access(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from dip import users
    from dip.main import workspace

    monkeypatch.setenv("DIP_V2", "1")
    monkeypatch.setattr(users, "ACCESS", tmp_path)
    app = TestClient(workspace(), base_url="http://localhost")
    assert app.get("/api/v1/live").status_code == 200
    assert app.get("/api/v1/health").status_code == 401
    assert (
        app.get(
            "/mysql/api/v1/openapi.json", headers={"Authorization": "Basic ?"}
        ).status_code
        == 401
    )
    for name in ["..", "../admin", ""]:
        with pytest.raises(ValueError):
            users.issue(tmp_path, name, ["mysql"])
    with pytest.raises(ValueError):
        users.issue(tmp_path, "sam", ["all"])
    auth = ("sam", users.issue(tmp_path, "sam", ["mysql"]))
    assert auth[1] not in users.record(tmp_path, "sam").read_text()
    assert app.get("/mysql/api/v1/openapi.json", auth=auth).status_code == 200
    for path in (
        "/",
        "/api/v1/metrics",
        "/api/v1/copilot",
        "/api/v1/findings",
        "/api/v1/queries",
    ):
        assert app.get(path, auth=auth).status_code == 403
    new = ("sam", users.issue(tmp_path, "sam", ["primary"]))
    assert app.get("/mysql/api/v1/health", auth=auth).status_code == 401
    assert app.get("/mysql/api/v1/plan", auth=new).status_code == 403
    assert app.get("/api/v1/openapi.json", auth=new).status_code == 200
    users.record(tmp_path, "sam").unlink()
    assert app.get("/api/v1/openapi.json", auth=new).status_code == 401
    monkeypatch.setenv("DIP_CLOUD", "1")
    with pytest.raises(ValueError, match="local only"):
        workspace()


def test_model_orders_only_local_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from dip import copilot
    from dip.history import Metric

    now = datetime.now(UTC)
    rows = [
        Metric(
            sample_id=uuid4(),
            slot_utc=now - timedelta(seconds=15 * (4 - i)),
            captured_at=now,
            commits_per_s=i,
            rollbacks_per_s=0,
            active_count=None,
            lock_wait_count=None,
            rate_reason=None,
            quality={},
        )
        for i in range(5)
    ]
    monkeypatch.delenv("DIP_COPILOT", raising=False)
    fallback = copilot.explain(rows, now, "change")
    assert fallback.source == "rules" and fallback.message.startswith("Commits")
    monkeypatch.setattr(copilot, "rank", lambda *_: 1)
    answer = copilot.explain(rows, now, "change")
    assert answer.source == "local_model" and answer.message.startswith("Rollbacks")
    assert sorted(answer.message.split()) == sorted(fallback.message.split())
    assert answer.samples == [r.sample_id for r in rows]
    rows[2].rate_reason = "gap"
    assert copilot.explain(rows, now, "change").source == "insufficient"
