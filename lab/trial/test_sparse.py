from uuid import uuid4

import pytest

from dip.performance import analyze
from tests.test_performance import END, incident


@pytest.mark.parametrize("ms,calls,locks", [(10, 10, 0), (10, 30, 0), (30, 10, 3)])
def test_sparse_trial(ms, calls, locks):
    from lab.sparse_trial import capacity, size, transform

    rows = incident(ms, calls, locks)
    # Add a stable inactive group to otherwise changing counters.
    idle = dict(rows[0]["payload"]["queries"]["groups"][0], group=str(uuid4()))
    for row in rows:
        row["payload"]["queries"]["groups"].append(idle.copy())
    packed = list(transform(rows))
    assert size(packed) < size(rows)
    restored = list(transform(packed, decode=True))
    assert restored == rows
    assert analyze(restored, END) == analyze(rows, END)
    with pytest.raises(ValueError, match="predecessor"):
        list(transform(packed[1:], decode=True))
    for index in (3, 5):
        rows[index]["payload"]["restart"] += 1
    del rows[1]
    assert list(transform(list(transform(rows)), decode=True)) == rows
    assert capacity(40320, 3000000, 1000000, 1000000)[3] == 7


def test_sparse_size_comparison():
    from lab.sparse_trial import size, transform

    rows = incident(30, 10, 3)
    template = rows[0]["payload"]["queries"]["groups"][0]
    keys = [str(uuid4()) for _ in range(4)]
    idle = [dict(template, group=str(uuid4())) for _ in range(24)]
    for row in rows:
        groups = row["payload"]["queries"]["groups"]
        groups.extend(dict(groups[0], group=g) for g in keys)
        groups.extend(idle)
    packed = list(transform(rows))
    restored = list(transform(packed, decode=True))
    assert restored == rows
    assert analyze(restored, END) == analyze(rows, END)
    print("Full and sparse JSON bytes", size(rows), size(packed))
