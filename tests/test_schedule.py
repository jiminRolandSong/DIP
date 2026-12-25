from itertools import pairwise

import pytest

from dip.schedule import DEFAULT, at, parse

PHASES = parse(DEFAULT)
TOTAL = sum(seconds for _, seconds in PHASES)


def test_every_disturbance_follows_a_complete_comparison_window():
    for i, (name, _) in enumerate(PHASES):
        if name in {"surge", "latency", "contention"}:
            before = PHASES[i - 1]
            assert before[0] in {"baseline", "recovery"} and before[1] >= 360


def test_phase_follows_the_clock():
    start = TOTAL * 1000
    assert at(PHASES, start) == at(PHASES, start + 0.9)
    seen = [at(PHASES, start + s) for s in range(TOTAL)]
    assert [seen[0].name, seen[-1].name] == ["baseline", "idle"]
    assert seen[-1].left == 1 and seen[0].cycle == 1000
    assert at(PHASES, start + TOTAL).cycle == 1001
    for a, b in pairwise(seen):
        assert b.left == a.left - 1 or (a.left == 1 and b.index == a.index + 1)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "surge",
        "surge:0",
        "surge:6",
        "contention:99",
        "baseline:31",
        "drop:2",
        "surge:2,",
        "baseline: 5",
        ",".join(["idle:1"] * 17),
    ],
)
def test_bounds(value):
    with pytest.raises(ValueError):
        parse(value)
