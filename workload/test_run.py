import os
import subprocess
import time
from threading import Event
from unittest.mock import MagicMock

import psycopg
import pytest

from dip.schedule import Phase
from workload import run

ID = "dipdemo-0123456789abcdef"
ENV = {
    "RAILWAY_ENVIRONMENT_NAME": "staging",
    "RAILWAY_SERVICE_NAME": "dip-workload",
    "TARGET_HOST": run.HOST,
    "DIP_DEMO_ID": ID,
    "WORKLOAD_PASSWORD": "workload-canary",
    "DIP_TARGET_CA_PEM": "",
}
VALID = (ID, "lab", "workload", False, True, True, True)


def conn(*rows):
    fake = MagicMock()
    fake.execute.return_value.fetchone.side_effect = rows
    return fake


def runner(**env):
    return run.Runner(run.configure(ENV | env), "/ca", Event())


def test_disabled_by_default(monkeypatch, capsys):
    dial = MagicMock()
    monkeypatch.setattr(run.psycopg, "connect", dial)
    for value in (None, "0", "true", "yes", ""):
        env = ENV if value is None else ENV | {"DIP_WORKLOAD_ENABLED": value}
        monkeypatch.setattr(os, "environ", env)
        assert run.main() == 0
    dial.assert_not_called()
    assert '"disabled"' in capsys.readouterr().out


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RAILWAY_ENVIRONMENT_NAME", "production"),
        ("RAILWAY_SERVICE_NAME", "dip-agent"),
        ("TARGET_HOST", "dip-target.railway.internal"),
        ("TARGET_HOST", "db.aaaaaaaaaaaaaaaaaaaa.supabase.co"),
        ("DIP_DEMO_ID", "lab"),
        ("WORKLOAD_PASSWORD", ""),
        ("OBSERVER_PASSWORD", "x"),
        ("RECEIVER_PASSWORD", "x"),
        ("DATABASE_URL", "x"),
        ("STORE_HOST", "x"),
        ("SUPABASE_SERVICE_ROLE_KEY", "x"),
        ("DIP_AGENT_TOKEN", "x"),
        ("PGHOST", "x"),
        ("PGOPTIONS", "x"),
        ("RAILWAY_TCP_PROXY_DOMAIN", "x"),
        ("DIP_WORKLOAD_MAX_TPS", "21"),
        ("DIP_WORKLOAD_MAX_TPS", "-1"),
        ("DIP_WORKLOAD_MAX_MB", "9999"),
        ("DIP_SCHEDULE", "contention:30"),
    ],
)
def test_refused_before_any_connection(monkeypatch, capsys, key, value):
    dial = MagicMock()
    monkeypatch.setattr(run.psycopg, "connect", dial)
    env = ENV | {"DIP_WORKLOAD_ENABLED": "1", key: value}
    monkeypatch.setattr(os, "environ", env)
    assert run.main() == 2
    dial.assert_not_called()
    assert "canary" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("index", "value"),
    [
        (0, "dipdemo-ffffffffffffffff"),
        (1, "postgres"),
        (2, "observer"),
        (3, True),
        (4, False),
        (5, False),
        (6, False),
    ],
)
def test_wrong_identity_never_writes(index, value):
    row = list(VALID)
    row[index] = value
    fake = conn(tuple(row))
    with pytest.raises(run.Halt):
        run.verify(fake, run.configure(ENV))
    assert fake.execute.call_count == 1
    assert fake.execute.call_args.args[0].strip().startswith("SELECT")


@pytest.mark.parametrize("marker", [("other", False), (None, False), (ID, True)])
def test_marker_must_match_and_be_protected(marker):
    with pytest.raises(run.Halt):
        run.verify(conn(VALID, marker), run.configure(ENV))
    run.verify(conn(VALID, (ID, False)), run.configure(ENV))


def test_command_is_bounded_and_seeded():
    r = runner(DIP_WORKLOAD_MAX_TPS="5")
    phase = Phase("surge", 90, cycle=7, index=1)
    args = r.command(run.LOADS["surge"], phase)
    assert "--rate=5" in args and "--time=90" in args and "--client=4" in args
    assert args == r.command(run.LOADS["surge"], phase)
    assert "--random-seed=743" in args
    for load in run.LOADS.values():
        assert load.rate <= 10 and load.clients <= 4 and load.span < run.ACCOUNTS
        # Every client can wait its turn on one row before lock_timeout.
        assert load.hold * load.clients < 5000


def test_storage_budget_stops_before_load(monkeypatch):
    r = runner(DIP_WORKLOAD_MAX_MB="32")
    monkeypatch.setattr(run, "verify", lambda *a: None)
    r.pgbench = MagicMock()
    with pytest.raises(run.Halt, match="Storage"):
        r.phase(conn((33_000_000,)), Phase("surge", 60, 0, 1))
    r.pgbench.assert_not_called()


@pytest.mark.parametrize("cause", ["stop", "switch", "overrun", "lost"])
def test_every_stop_path_ends_the_child(monkeypatch, cause):
    r = runner()
    child = subprocess.Popen(["sleep", "60"], stdout=subprocess.PIPE, text=True)
    monkeypatch.setattr(run, "allowed", lambda c: cause != "switch")
    if cause == "stop":
        r.stop.set()
    if cause == "lost":
        monkeypatch.setattr(
            run, "allowed", MagicMock(side_effect=psycopg.OperationalError)
        )
        with pytest.raises(psycopg.OperationalError):
            r.supervise(child, None, 60)
    else:
        why = r.supervise(child, None, 0 if cause == "overrun" else 60)
        assert (
            why
            == {"stop": "stopped", "switch": "disabled", "overrun": "overran"}[cause]
        )
    assert child.poll() is not None


def test_password_only_in_the_child_environment(monkeypatch):
    popen = MagicMock()
    monkeypatch.setattr(run.subprocess, "Popen", popen)
    runner().pgbench("-n")
    call = popen.call_args
    assert "workload-canary" not in " ".join(call.args[0])
    assert call.kwargs["env"]["PGSSLMODE"] == "verify-full"
    assert call.kwargs["stderr"] == subprocess.DEVNULL
    assert set(call.kwargs["env"]) <= {
        "PATH",
        "LD_LIBRARY_PATH",
        "PGPASSWORD",
        "PGSSLMODE",
        "PGSSLROOTCERT",
        "PGGSSENCMODE",
        "PGCONNECT_TIMEOUT",
        "PGAPPNAME",
        "PGOPTIONS",
    }


def test_driver_errors_back_off_without_text(monkeypatch, capsys):
    r = runner()
    waits = []
    r.stop = MagicMock(is_set=lambda: len(waits) > 3, wait=lambda s: waits.append(s))
    monkeypatch.setattr(
        r, "session", MagicMock(side_effect=psycopg.OperationalError("host-canary"))
    )
    assert r.run() == 0
    assert waits == [2, 4, 8, 16]
    assert "canary" not in capsys.readouterr().out


def test_time_budget_ends_cleanly(monkeypatch):
    r = runner(DIP_WORKLOAD_MAX_HOURS="1")
    now = time.monotonic()
    clock = iter([now, now, now + 1, now + 3601, now + 3601])
    monkeypatch.setattr(run.time, "monotonic", lambda: next(clock))
    r.session = MagicMock()
    assert r.run() == 0
    r.session.assert_called_once_with(now + 3600)


@pytest.mark.parametrize(("left", "expected"), [(600, 600), (7200, 3600)])
def test_the_earlier_limit_wins(monkeypatch, left, expected):
    r = runner(DIP_WORKLOAD_MAX_HOURS="1", DIP_WORKLOAD_UNTIL="2027-01-01T00:00:00Z")
    monkeypatch.setattr(run.time, "time", lambda: r.config.deadline - left)
    monkeypatch.setattr(run.time, "monotonic", lambda: 1000.0)
    r.session = MagicMock(side_effect=lambda _: r.stop.set())
    assert r.run() == 0
    r.session.assert_called_once_with(1000 + expected)


def test_a_restart_after_the_deadline_never_connects(monkeypatch, capsys):
    env = {"DIP_WORKLOAD_MAX_HOURS": "24", "DIP_WORKLOAD_UNTIL": "2026-12-26T11:28:00Z"}
    r = runner(**env)
    assert r.config.deadline == 1798284480
    monkeypatch.setattr(run.time, "time", lambda: r.config.deadline + 1)
    r.session = MagicMock()
    assert r.run() == 0
    r.session.assert_not_called()
    assert '"finished"' in capsys.readouterr().out


@pytest.mark.parametrize(
    "value", ["", "tomorrow", "2026-12-26", "2026-12-26T20:28:00+09:00"]
)
def test_unclear_deadline_is_refused(value):
    with pytest.raises(ValueError, match="UNTIL"):
        run.configure(ENV | {"DIP_WORKLOAD_UNTIL": value})


def test_light_requires_deadline_and_read_only_session():
    with pytest.raises(ValueError):
        runner(DIP_SCHEDULE="light")
    light = runner(DIP_SCHEDULE="light", DIP_WORKLOAD_UNTIL="2030-01-01T00:00:00Z")
    assert not light.config.phases
    for rows in [(("off",),), (("on",), (True,), (0, 300_000_000))]:
        with pytest.raises(run.Halt):
            light.light(conn(*rows), time.monotonic() + 10)
    fake = conn(("on",), (False,))
    light.light(fake, time.monotonic() + 10)
    assert fake.execute.call_count == 2


def test_light_rotation_and_stop():
    light = runner(DIP_SCHEDULE="light", DIP_WORKLOAD_UNTIL="2030-01-01T00:00:00Z")
    fake = conn(
        ("on",),
        (True,),
        (time.time(), 100),
        (1,),
        (True,),
        (2,),
        (True,),
        (3,),
        (True,),
        (4,),
        (False,),
    )
    light.stop.wait = MagicMock()
    light.light(fake, time.monotonic() + 15)
    commands = [c.args[0] for c in fake.execute.call_args_list]
    assert all(c.startswith(("SHOW ", "SELECT ")) for c in commands)
    assert all(sql in commands for sql in run.LIGHT_READS)
    assert light.stop.wait.call_count == 4
