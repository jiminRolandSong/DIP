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
        {"quality": {"statements": "available", "truncated": True}},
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
