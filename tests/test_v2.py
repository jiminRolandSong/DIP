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
    values = dict(rows=1, access="ref", cost=1, median_ms=1)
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
    from datetime import datetime, UTC
    from dip import copilot

    monkeypatch.setattr(
        copilot, "rank", lambda *_: pytest.fail("unexpected model call")
    )
    assert copilot.explain([], datetime.now(UTC), "change").source == "insufficient"
