from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from dip.analysis import STEP, Frame, Point, assess, summarize

G = UUID(int=1)
END = datetime(2026, 1, 1, tzinfo=UTC)


def series(rate=5, mean=20, waits=0):
    epoch = uuid4()
    rows = []
    for i in range(25):
        prior = min(i, 20) * 5
        calls = max(0, i - 20) * rate
        quality = {
            "scope": "database",
            "statements": "available",
            "wait_attribution": "available",
        }
        rows.append(
            Frame(
                uuid4(),
                END - (24 - i) * STEP,
                i * 15,
                epoch,
                END,
                END,
                0,
                quality,
                {
                    G: Point(
                        prior + calls,
                        prior * 10 + calls * mean,
                        3 if i > 24 - waits else 0,
                    )
                },
            )
        )
    return rows


@pytest.mark.parametrize(
    "rate,mean,waits,rules",
    [
        (5, 20, 1, ["slowdown"]),
        (10, 20, 2, ["slowdown", "possible_lock_contention"]),
        (10, 12, 2, ["volume"]),
        (10, 8, 0, ["volume"]),
        (10, 12.01, 0, []),
        (9, 10, 0, []),
        (5, 19.99, 3, []),
    ],
)
def test_rules(rate, mean, waits, rules):
    status, hits = assess(series(rate, mean, waits), END)
    assert status["status"] == ("matched" if rules else "no_match")
    assert [code for _, code in hits] == rules


def test_weighted():
    rows = series()[:3]
    for r, (calls, ms) in zip(
        rows, [(100, 800), (130, 1400), (140, 1440)], strict=True
    ):
        r.groups[G] = Point(calls, ms, None)
    assert summarize(rows[:2], G).calls_per_s == 2
    assert summarize(rows, G).mean_ms == 16
    assert summarize(series(0)[-5:], G).mean_ms is None


@pytest.mark.parametrize(
    "change",
    [
        {"evictions": 2},
        {"restart": None},
        {"tick": 0},
        {"epoch": uuid4()},
        {"quality": {"statements": "restricted"}},
        {"quality": {"statements": "unsupported"}},
        {"quality": {"statements": "available", "scope": "observer"}},
        {"quality": {"statements": "available", "clock_skew": True}},
        {"groups": {}},
        {"groups": {G: Point(1, 0, None)}},
    ],
)
def test_abstain(change):
    rows = series()
    rows[8] = replace(rows[8], **change)
    status, hits = assess(rows, END)
    assert status["status"] == "insufficient" and not hits


def test_partial_list_compares_only_groups_seen_throughout():
    rows = series()
    rows = [replace(r, quality=r.quality | {"truncated": True}) for r in rows]
    late = uuid4()
    rows[-1].groups[late] = Point(1000, 90000, 0)
    status, hits = assess(rows, END)
    assert list(hits) == [(G, "slowdown")]
    assert status["excluded"] == {str(late): "missing_or_reset"}


def test_gap_and_minimum():
    rows = series(4)
    assert assess(rows, END)[0]["status"] == "insufficient"
    del rows[3]
    assert assess(rows, END)[0]["reason"] == "gap"


def test_unrelated_waits():
    rows = series()
    for i, r in enumerate(rows):
        r.groups[uuid4()] = Point(i, 1, 3)
    assert list(assess(rows, END)[1]) == [(G, "slowdown")]


def test_unknown_waits_and_negative_contribution():
    from dip.analysis import compare

    rows = series(5, 5)
    rows[-1].quality["wait_attribution"] = "restricted"
    current = summarize(rows[-5:], G)
    assert current.lock_samples is None
    assert compare(summarize(rows[:-4], G), current)["change_ms_per_s"] < 0


def resumed(idle, current=30, mean=10):
    rows = series()
    calls = elapsed = 0
    for i, row in enumerate(rows):
        delta = 0 if i <= idle else 30 if i <= 20 else current
        calls += delta
        elapsed += delta * (10 if i <= 20 else mean)
        row.groups[G] = Point(calls, elapsed, int(i > 20))
    return rows


@pytest.mark.parametrize("idle", range(1, 20))
def test_return_to_normal_is_not_a_surge(idle):
    status, hits = assess(resumed(idle), END)
    assert status["eligible"] == 1
    assert not hits


def test_surge_and_lock_after_idle():
    assert (G, "volume") in assess(resumed(16, current=60), END)[1]
    assert (G, "possible_lock_contention") in assess(resumed(16, mean=25), END)[1]


def test_volume_waits_for_a_minute_of_history_after_idle():
    assert not assess(resumed(17, current=60), END)[1]
    assert (G, "volume") in assess(resumed(16, current=60), END)[1]
    assert not assess(resumed(16, current=59), END)[1]


def test_recovery_uses_measured_elapsed_seconds():
    rows = resumed(16, current=60)
    rows[16] = replace(rows[16], tick=rows[16].tick + 1)
    assert not assess(rows, END)[1]
