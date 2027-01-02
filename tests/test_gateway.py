import hashlib
import json
import secrets
import ssl
from unittest.mock import Mock
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from dip import gateway
from dip.schedule import DEMO, at, parse
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample

HOST = "demo.up.railway.app"


@pytest.fixture
def edge(monkeypatch):
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    client = TestClient(
        gateway.create_app(HOST, digest, ssl.create_default_context(), "192.0.2.1"),
        client=("192.0.2.1", 1234),
        base_url="https://" + HOST,
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "192.0.2.2"},
    )
    mock = Mock(return_value=201)
    monkeypatch.setattr(gateway, "forward", mock)
    return (
        client,
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        mock,
    )


def test_boundary(edge):
    client, auth, upstream = edge
    assert client.get("/").headers["cache-control"] == "no-store"
    assert (
        "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]
    )
    for url in (
        "/docs",
        "/api/v1/health",
        "/live.json?private=1",
        "/live%2ejson",
        "/login",
    ):
        assert client.get(url).status_code == 404
    for changes, code in [
        ({"Host": "wrong.test"}, 403),
        ({"X-Forwarded-Proto": "http"}, 403),
        ({"Authorization": "Bearer " + secrets.token_urlsafe(32)}, 401),
        ({"Origin": "https://example.test"}, 401),
        ({"Cookie": "foo"}, 401),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Type": "text/plain"}, 415),
        ({}, 422),
    ]:
        assert (
            client.post(HEARTBEAT, headers=auth | changes, content=b"{}").status_code
            == code
        )
    assert client.post(HEARTBEAT, headers=auth, content=b"x" * 2049).status_code == 413
    assert client.post(SAMPLES, headers=auth, content=b"x" * 20481).status_code == 413
    upstream.assert_not_called()


def test_feed(edge, monkeypatch):
    client, headers, upstream = edge
    point = {
        "version": 2,
        "engine": "postgresql",
        "event_id": secrets.token_hex(16),
        "epoch": secrets.token_hex(16),
        "sequence": 2,
        "observed": 1000,
        "status": "available",
        "tick": 1,
        "commits": 12345,
        "rollbacks": 90,
        "restart": 10,
        "scope": "database",
        "target_time": 1000,
        "activity": "available",
        "active": 8,
        "waits": 3,
    }
    monkeypatch.setattr(gateway, "time", lambda: 1010)
    empty = {
        "heartbeat": None,
        "agent": None,
        "points": [],
        "queries": [],
        "since": None,
        "incidents": [],
        "details": [],
        "outages": [],
        "schedule": None,
    }
    for code in (200, 401, 429, 502):
        upstream.return_value = code
        assert client.post(SAMPLES, headers=headers, json=point).status_code == code
        assert client.get("/live.json").json() == empty
    upstream.return_value = 201
    assert client.post(SAMPLES, headers=headers, json=point).status_code == 201
    restricted = point | {
        "activity": "restricted",
        "active": None,
        "waits": None,
        "observed": 1005,
    }
    assert client.post(SAMPLES, headers=headers, json=restricted).status_code == 201
    assert client.get("/live.json").json() == {
        "heartbeat": None,
        "agent": None,
        "points": [
            [10, 8, 3, None, None, None, None],
            [5, None, None, None, None, None, None],
        ],
        "queries": [],
        "since": 10,
        "incidents": [],
        "details": [],
        "outages": [],
        "schedule": None,
    }
    monkeypatch.setattr(gateway, "time", lambda: 1605)
    assert client.get("/live.json").json() == empty | {"since": 605}


def test_separate_limits(edge, monkeypatch):
    client, _, upstream = edge
    monkeypatch.setattr(gateway, "monotonic", lambda: 1)
    for _ in range(8):
        assert client.post(HEARTBEAT).status_code == 401
    assert client.post(SAMPLES).status_code == 429
    assert (
        client.post(
            SAMPLES, headers={"X-Forwarded-For": "::ffff:192.0.2.2"}
        ).status_code
        == 429
    )
    for _ in range(4):
        assert (
            client.post(SAMPLES, headers={"X-Forwarded-For": "192.0.2.3"}).status_code
            == 401
        )
    assert (
        client.post(SAMPLES, headers={"X-Forwarded-For": "192.0.2.4"}).status_code
        == 429
    )
    assert client.get("/live.json").status_code == 200
    monkeypatch.setattr(gateway, "monotonic", lambda: 2)
    assert client.post(HEARTBEAT).status_code == 401
    upstream.assert_not_called()


def test_no_redirect_or_private_error(monkeypatch):
    conn = Mock()
    monkeypatch.setattr(gateway.http.client, "HTTPSConnection", Mock(return_value=conn))
    conn.getresponse.return_value.status = 307
    assert gateway.forward(HEARTBEAT, b"", "", ssl.create_default_context()) == 502
    conn.request.side_effect = ssl.SSLCertVerificationError()
    assert gateway.forward(HEARTBEAT, b"", "", ssl.create_default_context()) == 502
    assert conn.close.call_count == 2


@pytest.mark.parametrize(
    "key",
    [
        "STORE_HOST",
        "RECEIVER_PASSWORD",
        "DIP_AGENT_TOKEN",
        "RAILWAY_TCP_PROXY_DOMAIN",
        "DIP_RECEIVER_KEY_PEM",
        "RAILWAY_ENVIRONMENT_NAME",
    ],
)
def test_credentials_stay_out(monkeypatch, key):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "dip-gateway")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", HOST)
    monkeypatch.setenv("DIP_RECEIVER_CA_PEM", "")
    monkeypatch.setenv(key, "unexpected")
    with pytest.raises(ValueError, match="isolated staging"):
        gateway.main()


def test_ambiguous_source(edge):
    client, _, backend = edge
    for source in ("", "invalid", "192.0.2.1, 192.0.2.2", "fe80::1%host"):
        assert (
            client.get("/live.json", headers={"X-Forwarded-For": source}).status_code
            == 403
        )
    assert (
        client.get(
            "/live.json",
            headers=[
                ("X-Forwarded-For", "192.0.2.1"),
                ("X-Forwarded-For", "192.0.2.2"),
            ],
        ).status_code
        == 403
    )
    assert client.get("/", headers={"Forwarded": "proto=https"}).status_code == 403
    backend.assert_not_called()


@pytest.mark.parametrize("peers", ["", "*", "0.0.0.0", "10.0.0.0/8", "::", "localhost"])
def test_no_wildcard_edge(peers):
    with pytest.raises(ValueError):
        gateway.create_app(HOST, "a" * 64, ssl.create_default_context(), peers)


def counters(slot, work, *, calls=30, cost=5000, locks=0, **changes):
    """One accepted sample. Work is the number of finished 15-second steps."""
    return Sample.model_validate(
        {
            "version": 2,
            "engine": "postgresql",
            "event_id": uuid4(),
            "epoch": EPOCH,
            "sequence": slot,
            "observed": slot + 1,
            "tick": float(slot),
            "status": "available",
            "commits": 1000 + work * calls,
            "rollbacks": 0,
            "scope": "database",
            "restart": 10**15,
            "target_time": slot + 1,
            "activity": "available",
            "active": 3 if locks else 0,
            "waits": locks,
            "queries": {
                "status": "available",
                "reset_us": 10**15,
                "evictions": 0,
                "truncated": False,
                "groups": (
                    {
                        "group": EPOCH,
                        "calls": work * calls,
                        "execution_us": work * calls * cost,
                        "locks": locks,
                    },
                ),
            },
            **changes,
        }
    )


EPOCH = uuid4()
START = 1_800_000_000


def feed_of(samples):
    feed = gateway.Feed()
    for sample in samples:
        feed.record(sample)
    return feed


def test_rates_and_rules_come_from_adjacent_accepted_samples():
    samples = [counters(START + 15 * i, i) for i in range(25)]
    feed = feed_of(samples)
    now = START + 15 * 24 + 5
    points = feed.snapshot(now)["points"]
    assert points[0] == [364, 0, 0, None, None, None, None]
    assert points[-1] == [4, 0, 0, 2.0, 0.0, 5.0, []]
    # Late delivery in any order gives the same view.
    mixed = samples[::2] + samples[1::2]
    assert feed_of(mixed).snapshot(now) == feed.snapshot(now)
    # One lost sample leaves a gap instead of a guess.
    gap = feed_of(samples[:20] + samples[21:]).snapshot(now)["points"]
    assert gap[20][3] is None and gap[-1][6] is None


def test_lock_signal_needs_slower_calls_and_sampled_waits():
    samples = [counters(START + 15 * i, i) for i in range(21)]
    for i in range(21, 25):
        base = samples[20].queries.groups[0]
        extra = i - 20
        group = {
            "group": EPOCH,
            "calls": base.calls + extra * 30,
            "execution_us": base.execution_us + extra * 30 * 400_000,
            "locks": 3,
        }
        queries = samples[20].queries.model_dump() | {"groups": (group,)}
        samples.append(counters(START + 15 * i, i, locks=3, queries=queries))
    view = feed_of(samples).snapshot(START + 365)
    assert view["points"][-1][5:] == [400.0, ["lock", "slower"]]
    text = json.dumps(view)
    assert str(EPOCH) not in text and "group" not in text


def test_query_ranking_has_numbers_only_and_expires():
    other = uuid4()

    def sample(i, second=0, **changes):
        base = counters(START + 15 * i, i).queries.model_dump()
        slow = base["groups"][0] | {
            "group": other,
            "calls": i * 15,
            "execution_us": i * 15 * 40_000 + second,
            "locks": 2,
        }
        return counters(
            START + 15 * i,
            i,
            locks=2,
            queries=base | {"groups": (*base["groups"], slow)} | changes,
        )

    samples = [sample(i) for i in range(6)]
    feed = feed_of(samples)
    now = START + 80
    view = feed.snapshot(now)
    # The heavier group leads although it has fewer calls.
    assert [q[1:] for q in view["queries"]] == [
        [1.0, 40.0, 40.0, 2],
        [2.0, 10.0, 5.0, 0],
    ]
    assert sorted(q[0] for q in view["queries"]) == [1, 2]
    text = json.dumps(view)
    assert str(other) not in text and str(EPOCH) not in text
    # Labels stay with their group. A stale sample ranks nothing.
    label = view["queries"][0][0]
    feed.record(sample(6))
    assert feed.snapshot(START + 95)["queries"][0][0] == label
    assert feed.snapshot(START + 200)["queries"] == []
    # A gap, a statistics reset or a truncated list withholds the ranking.
    assert feed_of(samples[:3] + samples[4:]).snapshot(now)["queries"] == []
    for change in ({"reset_us": 10**15 + 1}, {"truncated": True}, {"evictions": 1}):
        broken = feed_of([*samples[:5], sample(5, **change)])
        assert broken.snapshot(now)["queries"] == []


def test_history_is_bounded_and_calendar_is_opt_in(edge, monkeypatch):
    feed = feed_of(counters(START + 15 * i, i) for i in range(200))
    assert len(feed.rows) == 64 and len(feed.signals) <= 64
    assert len(feed.snapshot(START + 15 * 199 + 5)["points"]) == 40
    assert len(json.dumps(feed.snapshot(START + 3000))) < 8192  # Worker limit.
    assert edge[0].get("/live.json").json()["schedule"] is None
    app = gateway.create_app(
        HOST, "a" * 64, ssl.create_default_context(), "192.0.2.1", "baseline:8,idle:2"
    )
    client = TestClient(
        app,
        client=("192.0.2.1", 1),
        base_url="https://" + HOST,
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "192.0.2.2"},
    )
    monkeypatch.setattr(gateway, "time", lambda: 600 * 9 + 500)
    assert client.get("/live.json").json()["schedule"] == ["idle", 100]


def slowed(i, start, stop, cost=400_000, locks=3):
    """Work at a steady rate that costs more between two steps."""
    slow = max(0, min(i, stop) - start)
    base = counters(START + 15 * i, i).queries.model_dump()
    group = base["groups"][0]
    waits = locks if start < i <= stop else 0
    group = group | {
        "execution_us": group["execution_us"] + slow * 30 * (cost - 5000),
        "locks": waits,
    }
    queries = base | {"groups": (group,)}
    return counters(START + 15 * i, i, locks=waits, queries=queries)


def test_incident_log_joins_one_disturbance_and_outlives_the_samples():
    samples = [slowed(i, 24, 32) for i in range(120)]
    feed = feed_of(samples)
    now = START + 15 * 119 + 5
    assert feed.snapshot(now)["points"][0][0] < 600  # The disturbance is older.
    [entry] = feed.snapshot(now)["incidents"]
    start, end, code, query, *facts = entry
    assert start > end > 1200 and (code, query) == ("lock", 1)
    assert facts[:2] == [2.0, 2.0] and facts[2] < 100 and facts[3] == 400.0
    assert facts[4] == 4
    # The strongest window keeps 20 intervals before and 4 during.
    [[age, intervals]] = feed.snapshot(now)["details"]
    assert end <= age <= start and len(intervals) == 24
    assert intervals[:20] == [[2.0, 10.0, 0]] * 20
    assert intervals[20:] == [[2.0, 800.0, 3]] * 4
    # Delivery order does not change the log, and no group hash leaves it.
    mixed = feed_of([s for j in range(0, 120, 8) for s in reversed(samples[j : j + 8])])
    assert mixed.incidents == feed.incidents
    assert mixed.snapshot(now)["details"] == feed.snapshot(now)["details"]
    assert str(EPOCH) not in json.dumps(feed.snapshot(now))
    assert feed.snapshot(now + gateway.DAY)["incidents"] == []
    assert feed.snapshot(now + gateway.DAY)["details"] == []


def test_logs_are_bounded_and_fit_the_worker_limit():
    feed = feed_of(counters(START + 15 * i, i) for i in range(64))
    last = max(feed.rows)
    facts = ("lock", 100, 1234.56, 1234.56, 12345.67, 12345.67, 4)
    feed.found = {last - 300 * i: facts for i in range(280)}
    feed.found[last - gateway.DAY - 15] = facts
    for i in range(30):
        feed.record(beat(last - 90 * (30 - i)))
    interval = [12345.67, 123456.7, 100]
    feed.traces = {s: [interval] * 24 for s in feed.found}
    feed.record(counters(last + 15, 64))
    assert len(feed.traces) == gateway.TRACED
    assert last - gateway.DAY - 15 not in feed.found
    view = feed.snapshot(last + 20)
    assert len(view["incidents"]) == gateway.LOG
    assert len(view["outages"]) == gateway.OUTAGES
    assert 1 < len(view["details"]) < gateway.TRACED
    assert len(json.dumps(view)) < 8192


def beat(observed):
    return Heartbeat(
        version=2,
        engine="postgresql",
        event_id=uuid4(),
        epoch=EPOCH,
        sequence=observed,
        observed=observed,
        poll=2,
        status="available",
        queued=0,
        oldest_seconds=0,
        dropped=0,
        storage_error=False,
    )


def test_outage_counts_samples_that_arrive_late():
    feed = gateway.Feed()
    for i in range(3):
        feed.record(beat(START + 15 * i))
        feed.record(counters(START + 15 * i, i))
    assert feed.snapshot(START + 40)["outages"] == []
    # The newest sample can arrive before the first heartbeat.
    feed.record(counters(START + 105, 7))
    feed.record(beat(START + 120))
    assert feed.snapshot(START + 125)["outages"] == [[95, 5, 1, 5]]
    for i in (6, 5, 4, 5):
        feed.record(counters(START + 15 * i, i))
    assert feed.snapshot(START + 125)["outages"] == [[95, 5, 4, 5]]
    assert feed.snapshot(START + 125)["since"] == 125


def test_private_health_never_reaches_public_feed(edge):
    client, headers, upstream = edge
    point = counters(
        START,
        1,
        health={
            "connections": 2,
            "max_connections": 100,
            "hits": 0,
            "reads": 0,
            "deadlocks": 0,
            "temp_files": 0,
            "temp_bytes": 0,
        },
    )
    assert (
        client.post(
            SAMPLES, headers=headers, content=point.model_dump_json()
        ).status_code
        == 422
    )
    upstream.assert_not_called()
    assert client.get("/live.json").json()["points"] == []


def test_private_sessions_refused(edge):
    client, headers, upstream = edge
    event = counters(START, 1, sessions="restricted")
    assert (
        client.post(
            SAMPLES, headers=headers, content=event.model_dump_json()
        ).status_code
        == 422
    )
    upstream.assert_not_called()


def test_rolling_coverage_is_bounded_late_and_gap_aware():
    from dip.demo_metrics import WEEK, Coverage

    coverage = Coverage()

    def add(i):
        coverage.add(
            {
                "slot": START + i * 15,
                "payload": {
                    "status": "available",
                    "sessions": {"visibility": "database", "lock_waiters": 1},
                },
            }
        )

    add(0)
    add(2)
    assert coverage.report(START + 30) == [[3, 2, 2, 2, 2]]
    add(1)
    add(1)
    assert coverage.report(START + 30) == [[3, 3, 3, 3, 3]]
    for i in range(3, WEEK + 1):
        add(i)
    add(0)
    assert max(b.bit_length() for b in coverage.bits) == WEEK
    assert coverage.report(START + WEEK * 15) == [[5760] * 5] * 7
    assert coverage.report(START + 2 * WEEK * 15) == [[5760, 0, 0, 0, 0]] * 7


def test_measured_replay_and_expiry():
    feed = gateway.Feed(measured=True)
    for i in range(34):
        feed.record(slowed(i, 24, 32))
    point = START + 15 * 34
    view = feed.snapshot(point)
    assert view["comparisons"][0] == [2, 2, 0, None, 0]
    assert view["measured"]["scope"] == "not collected"
    feed.record(counters(point, 34, sessions="denied"))
    assert feed.snapshot(point + 1)["measured"]["scope"] == "denied"
    assert feed.snapshot(point + 46)["measured"] is None
    assert feed.snapshot(point + gateway.DAY)["comparisons"] == []
    assert str(EPOCH) not in json.dumps(view)


def test_measured_budget_preserves_newest_window_and_graph():
    feed = gateway.Feed(measured=True)
    feed.record(counters(START, 0))
    view = feed.snapshot(START + 5)
    view["details"] = [[i, [[12345.67, 123456.7, 100]] * 24] for i in range(8)]
    view["incidents"] = [
        [i, i, "lock", 123, 100.25, 100.5, 100.25, 200.5, 4] for i in range(20)
    ]
    view["points"] = [
        [i, 123, 45, 12.56, 45.56, 123.56, ["slower", "lock"]]
        for i in reversed(range(40))
    ]
    view["measured"]["links"] = [
        [1, i, 2**63 - 1, True, 2**63 - 1] for i in range(2, 18)
    ]
    gateway.fit_view(view)
    assert view["limited"] and len(gateway.JSONResponse(view).body) <= 8192
    assert view["details"][0][0] == view["incidents"][0][0] == 0
    assert len(view["measured"]["links"]) == 16


def drift(i, offset=6, **changes):
    slot = START + i * 15
    return counters(slot, i, target_time=slot + 1 + offset, **changes)


@pytest.mark.parametrize("offset", [6, -6, 30])
def test_relative_rates_do_not_change_strict_history(offset):
    feed = feed_of([drift(i, offset) for i in range(25)])
    now = START + 362
    view = feed.snapshot(now)
    assert view["clock"] == "relative"
    assert view["points"][1][3] is None
    assert all(p[3:] == [2.0, 0.0, 5.0, None] for p in view["points"][2:-1])
    assert view["points"][-1][3:] == [2.0, 0.0, 5.0, []]
    assert view["queries"][0][1:4] == [2.0, 10.0, 5.0]
    assert not view["incidents"]
    assert "clock" not in feed.snapshot(now + 45)
    strict = gateway.history([dict(row) for row in feed.rows.values()])
    assert all(r["commits_per_s"] is None for r in strict)
    assert strict[-1]["rate_reason"] == "clock"
    assert not any("rate_reason" in row for row in feed.rows.values())


@pytest.mark.parametrize(
    "change",
    [
        {"epoch": uuid4()},
        {"restart": 100},
        {"reset": 20},
        {"scope": "observer"},
        {"tick": START + 33},
        {"commits": 1},
        {"offset": 9},
    ],
)
def test_skew_never_masks_a_discontinuity(change):
    feed = feed_of([drift(0), drift(1), drift(2, **change)])
    view = feed.snapshot(START + 32)
    assert view["clock"] == "unstable"
    assert view["points"][-1][3:6] == [None] * 3


def test_clock_gap_and_late_arrival():
    feed = feed_of([drift(0), drift(2), drift(3)])
    assert feed.snapshot(START + 47)["clock"] == "unstable"
    feed.record(drift(1))
    assert feed.snapshot(START + 47)["clock"] == "relative"
    feed.record(drift(4, 0))
    assert feed.snapshot(START + 62)["clock"] == "unstable"
    feed.record(drift(5, 0))
    assert "clock" not in feed.snapshot(START + 77)


def test_skewed_ranking_needs_valid_statement_counters():
    samples = [drift(i) for i in range(7)]
    samples[-1] = drift(
        6, queries=samples[-1].queries.model_copy(update={"truncated": True})
    )
    view = feed_of(samples).snapshot(START + 92)
    assert view["points"][-1][3:6] == [2.0, 0.0, None]
    assert not view["queries"]


def test_quantized_drift_uses_actual_elapsed_seconds():
    samples = [
        drift(i, offset, tick=15.001 * i, calls=3000)
        for i, offset in enumerate([6, 7, 6])
    ]
    view = feed_of(samples).snapshot(START + 32)
    assert view["clock"] == "relative"
    assert view["points"][-1][3] == round(3000 / 15.001, 2)


def test_mid_window_statement_reset_blocks_relative_ranking():
    samples = [drift(i) for i in range(7)]
    samples[4] = drift(
        4, queries=samples[4].queries.model_copy(update={"evictions": 2})
    )
    view = feed_of(samples).snapshot(START + 92)
    assert not view["queries"]
    assert view["points"][-1][5] == 5.0


def test_quiet_is_verified_fresh_and_reversible():
    samples = [drift(i, calls=0) for i in range(6)]
    feed = feed_of(samples)
    now = START + 76
    view = feed.snapshot(now)
    assert view["quiet"] == 4 and view["points"][-1][5] is None
    assert not view["queries"]
    assert "quiet" not in feed.snapshot(now + 45)
    feed.record(drift(6))
    view = feed.snapshot(now + 15)
    assert "quiet" not in view and view["points"][-1][5] == 5
    assert view["queries"]
    samples[-1] = samples[-1].model_copy(
        update={"queries": samples[-1].queries.model_copy(update={"truncated": True})}
    )
    assert "quiet" not in feed_of(samples).snapshot(now)
    assert "quiet" not in feed_of([samples[0], samples[3]]).snapshot(now)


def disturbed(offsets, **last):
    """Five calm minutes, then one with ten times the time per call and locks."""
    samples, calls, us = [], 0, 0
    for i, offset in enumerate(offsets):
        calls += 30
        us += 30 * (50_000 if i > 20 else 5_000)
        group = {"group": EPOCH, "calls": calls, "execution_us": us}
        sample = drift(i, offset)
        queries = sample.queries.model_dump() | {
            "groups": ({**group, "locks": 2 if i > 20 else 0},)
        }
        changes = last if i == len(offsets) - 1 else {}
        samples.append(
            counters(
                START + i * 15,
                i,
                target_time=START + i * 15 + 1 + offset,
                locks=2 if i > 20 else 0,
                queries=queries,
                **changes,
            )
        )
    return samples


STEADY = [
    [7] * 25,
    [-7] * 25,
    [5] * 12 + [6] * 13,  # Crosses the shared limit inside one window.
    [6, 7] * 12 + [8],  # Whole seconds of a nearly constant offset.
]


@pytest.mark.parametrize("offsets", STEADY)
def test_steady_offset_gives_the_same_incident_as_aligned_clocks(offsets):
    now = START + 362
    strict = feed_of(disturbed([0] * 25)).snapshot(now)
    skewed = feed_of(disturbed(offsets))
    stored = [dict(r["payload"]) for r in skewed.rows.values()]
    view = skewed.snapshot(now)
    assert strict["incidents"][0][2] == "lock"
    for key in ("incidents", "details"):
        assert view[key] == strict[key]
    assert [r["payload"] for r in skewed.rows.values()] == stored
    assert [p["target_time"] - p["observed"] for p in stored] == offsets


@pytest.mark.parametrize(
    "samples",
    [
        disturbed([7] * 12 + [10] * 13),  # The database clock was stepped.
        disturbed([*range(-4, 21)]),  # One clock runs faster.
        disturbed([301] * 25),
        disturbed([7] * 25, tick=START + 365.0),  # The Agent clock was stepped.
        disturbed([7] * 25, restart=2 * 10**15),
        disturbed([7] * 25, epoch=uuid4()),
    ],
)
def test_unsteady_clocks_and_resets_give_no_incident(samples):
    view = feed_of(samples).snapshot(START + 362)
    assert view["points"][-1][6] is None and not view["incidents"]


def test_demo_calendar_shows_each_disturbance_once_under_a_steady_offset():
    phases = parse(DEMO)
    cycle = sum(seconds for _, seconds in phases)
    start = cycle * 650_000
    # Finished calls in 15 s and microseconds per call, near the measured trial.
    loads = {
        "surge": (120, 4_000),
        "latency": (30, 60_000),
        "contention": (48, 900_000),
    }
    feed, calls, us = gateway.Feed(), 0, 0
    sample_queries = counters(start, 0).queries.model_dump()
    for i in range(2 * cycle // 15 + 4):
        slot = start + i * 15
        name = at(phases, slot - 8).name
        count, cost = loads.get(name, (30, 4_000))
        calls += count
        us += count * cost
        locks = 3 if name == "contention" else 0
        group = {"group": EPOCH, "calls": calls, "execution_us": us, "locks": locks}
        queries = sample_queries | {"groups": (group,)}
        feed.record(
            counters(
                slot, i, target_time=slot + 8 + i % 2, locks=locks, queries=queries
            )
        )
    found = [entry[3] for entry in reversed(feed.incidents)]
    assert found == ["volume", "slower", "lock"] * 2


def test_incidents_resume_only_after_clean_window():
    feed = feed_of([drift(i) for i in range(6)])
    for i in range(6, 31):
        feed.record(drift(i, offset=0))
        view = feed.snapshot(START + 15 * i + 2)
        if i < 30:
            assert view["points"][-1][6] is None
    assert "clock" not in view and view["points"][-1][6] == []
