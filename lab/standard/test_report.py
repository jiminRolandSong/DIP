import json

import pytest

from lab.standard.report import parse, save

PG = """number of transactions actually processed: 10
number of failed transactions: 0 (0.000%)
latency average = 0.025 ms
tps = 1000.50 (without initial connection time)
"""
MY = """    transactions: 1000 (99.10 per sec.)
    ignored errors: 0 (0.00 per sec.)
    avg: 5.75
"""


@pytest.mark.parametrize(
    ("raw", "mysql"),
    [
        (PG.replace("transactions: 0", "transactions: 1"), False),
        (MY.replace("errors: 0", "errors: 1"), True),
        ("", True),
        ("FATAL\n" + MY, True),
    ],
)
def test_reject_failures(raw, mysql):
    with pytest.raises(ValueError):
        parse(raw, mysql)


def test_export(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ["pgbench", "iris", "sysbench"]:
        (tmp_path / key).write_text(
            "PRIVATE_CANARY\n" + (MY if key == "sysbench" else PG)
        )
    with pytest.raises(ValueError):
        save(tmp_path, 0, 2)
    with pytest.raises(ValueError):
        save(tmp_path, 21, 999)
    with pytest.raises(ValueError):
        save(tmp_path, 19, 1000)
    folder = save(tmp_path, 21, 1000)
    data = json.loads((folder / "results.json").read_text())
    assert data["workloads"]["sysbench"]["mean_ms"] == 5.75
    assert data["workloads"]["iris"]["transactions_per_second"] == 1000.5
    assert "1,000.50" in (folder / "index.html").read_text()
    assert all("PRIVATE_CANARY" not in file.read_text() for file in folder.iterdir())
