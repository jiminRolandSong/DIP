from unittest.mock import Mock

import pytest

from . import common, workload

MARKER = "dipm4-1234567890abcdef"
VALID = (MARKER, "lab", "workload", False, False, False, False, False, False)


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("LAB_ID", MARKER)
    monkeypatch.setenv("DIP_LAB", "1")


@pytest.mark.parametrize(
    "key",
    [
        "TARGET_HOST",
        "STORE_HOST",
        "TARGET_PORT",
        "PGHOSTADDR",
        "PGSERVICE",
        "RAILWAY_ENVIRONMENT_ID",
        "WORKLOAD_PASSWORD",
    ],
)
def test_override_refused(monkeypatch, key):
    monkeypatch.setenv(key, "canary")
    dial = Mock()
    monkeypatch.setattr(common.psycopg, "connect", dial)
    with pytest.raises(ValueError):
        workload.seed()
    dial.assert_not_called()


@pytest.mark.parametrize(
    "i,value",
    list(
        enumerate(
            ("different", "wrong", "observer", True, True, True, True, True, True)
        )
    ),
)
def test_wrong_identity_before_write(monkeypatch, i, value):
    bad = list(VALID)
    bad[i] = value
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = tuple(bad)
    monkeypatch.setattr(
        common,
        "endpoint",
        lambda role: Mock(translate_connect_args=lambda **kwargs: {}),
    )
    monkeypatch.setattr(common.psycopg, "connect", lambda **kwargs: conn)
    with pytest.raises(ValueError):
        workload.seed()
    conn.close.assert_called_once()
    conn.execute.assert_called_once()
    assert conn.execute.call_args.args[0].startswith("SELECT")


def test_holder_rolls_back_on_interrupt(monkeypatch):
    from unittest.mock import MagicMock

    conn = MagicMock()
    monkeypatch.setattr(workload, "connect", lambda *args: conn)
    monkeypatch.setattr(workload, "wait", lambda _: None)
    monkeypatch.setattr(workload.time, "sleep", Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        workload.hold(0, 5, 35)
    conn.__enter__.return_value.execute.assert_called_with("ROLLBACK")
    conn.__exit__.assert_called_once()
