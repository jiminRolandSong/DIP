from datetime import UTC, datetime

import pytest

from dip import replay
from dip.alerts import inbox

T = 1800000000


def iso(offset):
    return datetime.fromtimestamp(T + offset, UTC).isoformat()


def incident(**changes):
    return {
        "id": "one",
        "source": "shop",
        "revision": "rev",
        "label": "<shop>",
        "rule": "contention",
        "evidence": {"reason": "waits", "first_slot": T},
        "opened": iso(31),
        "acknowledged": iso(45),
        "closed": iso(75),
        "outcome": "recovered",
    } | changes


def rows(baseline=320):
    commits = 0
    result = []
    for offset in range(-315, 301, 15):
        slot = T + offset
        waiting = 0 <= offset < 75
        commits += 15 * (42 if waiting else baseline)
        result.append(
            {
                "slot": slot,
                "payload": {
                    "status": "available",
                    "observed": slot,
                    "target_time": slot,
                    "epoch": "private-epoch",
                    "event_id": "private-event",
                    "restart": 1,
                    "reset": None,
                    "scope": "database",
                    "tick": slot,
                    "commits": commits,
                    "rollbacks": 0,
                    "sessions": {
                        "visibility": "database",
                        "running": 1,
                        "idle": 0,
                        "idle_tx": 1,
                        "long_queries": 0,
                        "long_transactions": 1,
                        "oldest_query_s": 2,
                        "oldest_transaction_s": 60,
                        "lock_waiters": int(waiting),
                        "links": [
                            {
                                "blocker": 1,
                                "waiter": 2,
                                "idle_transaction": True,
                                "wait_ms": 200,
                                "transaction_s": 60,
                            }
                        ]
                        if waiting
                        else [],
                    },
                },
            }
        )
    return result


def report(samples):
    notices = [
        {"incident": "one", "transition": "opened", "delivered": iso(33)},
        {"incident": "two", "transition": "opened", "delivered": iso(38)},
    ]
    return replay.analyze(incident(), notices, samples, "onset", T + 400)


def test_compare_and_replay():
    data = report(rows())
    assert len(data["items"]) == 41 and data["missing"] == 0
    assert data["duration_s"] == 44
    assert [x[1] for x in data["timeline"]] == [
        "opened",
        "opened notice delivered",
        "acknowledged",
        "closed",
    ]
    assert data["comparison"]["before"]["mean_tps"] == 320
    assert data["comparison"]["during"]["mean_tps"] == 42
    assert data["comparison"]["after"]["peak_waiters"] == 0
    assert data["change_pct"] == pytest.approx(-86.875)
    html = replay.render(data, "shop")
    assert "private-" not in str(data) and "<shop>" not in html
    assert "S1" in html and "200 ms" in html and f"/copilot/shop?end={T}" in html


@pytest.mark.parametrize(
    "fault", ["restart", "gap", "clock", "empty", "idle", "failure"]
)
def test_no_unsupported_change(fault):
    samples = rows(0 if fault == "idle" else 320)
    if fault == "empty":
        samples = []
    elif fault == "gap":
        samples.pop(21)
    elif fault == "failure":
        samples[21]["payload"] = {"status": "restricted", "observed": T}
    elif fault != "idle":
        samples[21]["payload"]["restart" if fault == "restart" else "tick"] = 2
    data = report(samples)
    assert data["change_pct"] is None
    assert "15-second snapshots" in replay.render(data, "shop")


def test_filter_partial_and_time_bounds():
    event = incident(closed=None, outcome=None)
    data = {"incidents": [event], "inbox": []}
    assert "Sustained lock waits" in inbox(data)
    assert "&lt;shop&gt;" in replay.center(data, "acknowledged")
    assert "No matching" in replay.center(data, "open")
    samples = rows()
    for r in samples:
        r["payload"]["sessions"]["visibility"] = "visible"
    result = replay.analyze(event, [], samples, "onset", T + 31)
    assert (
        result["end"] == T + 30
        and result["comparison"]["during"]["peak_waiters"] is None
    )
    assert "Restricted visibility" in replay.render(result, "shop")
    assert replay.window(incident(closed=iso(7200)), "closure", T + 8000) == (
        T,
        T + 7200,
        T + 6900,
        T + 7500,
    )
