"""Only publish parsed aggregate counters from fixed lab tools."""

import json
import math
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path


def read(text: str, pattern: str) -> float:
    match = re.search(pattern, text, re.MULTILINE)
    if not match:
        raise ValueError("Missing benchmark field")
    return float(match[1])


def parse(text: str, mysql: bool = False) -> dict:
    if mysql:
        count = int(read(text, r"transactions:\s+(\d+)"))
        rate = read(text, r"transactions:\s+\d+\s+\(([\d.]+) per sec")
        mean = read(text, r"^\s*avg:\s+([\d.]+)")
        failures = read(text, r"ignored errors:\s+(\d+)")
    else:
        count = int(read(text, r"number of transactions actually processed: (\d+)"))
        rate = read(text, r"^tps = ([\d.]+)")
        mean = read(text, r"latency average = ([\d.]+)")
        failures = read(text, r"number of failed transactions: (\d+)")
    if (
        failures
        or count <= 0
        or rate <= 0
        or not math.isfinite(rate + mean)
        or "FATAL" in text
    ):
        raise ValueError("Invalid benchmark run")
    return {"transactions": count, "transactions_per_second": rate, "mean_ms": mean}


def save(root: Path, pg: int, my: int) -> Path:
    if min(pg, my) <= 0:
        raise ValueError("Both agent counters must advance")
    results = {
        key: parse((root / key).read_text(), key == "sysbench")
        for key in ("pgbench", "iris", "sysbench")
    }
    if my != results["sysbench"]["transactions"] or pg < sum(
        results[k]["transactions"] for k in ("pgbench", "iris")
    ):
        raise ValueError("Workload and agent counters disagree")
    data = {
        "finished_utc": datetime.now(UTC).isoformat(),
        "seconds_each": 12,
        "clients": 2,
        "seed": 42,
        "postgres_commit_delta": pg,
        "mysql_explicit_commit_delta": my,
        "workloads": results,
    }
    parent = Path("measurements")
    parent.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=parent, prefix="standard-"))
    (out / "results.json").write_text(json.dumps(data, indent=2) + "\n")
    cells = "".join(
        f"<tr><th>{name}</th><td>{values['transactions_per_second']:,.2f}</td><td>{values['mean_ms']:.3f}</td></tr>"
        for name, values in results.items()
    )
    (
        out / "index.html"
    ).write_text(f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>DIP workload results</title><style>body{{background:#101923;color:#edf6fa;font:16px/1.6 system-ui;max-width:750px;margin:6vh auto;padding:16px}}table{{width:100%;font-variant-numeric:tabular-nums}}td,th{{text-align:right;border-bottom:1px solid #345;padding:10px}}th:first-child{{text-align:left;color:#54dfc0}}</style>
<h1>DIP workload results</h1><p>{data["finished_utc"]} · 12 seconds each · 2 clients</p>
<table><tr><th>Workload</th><th>TPS</th><th>Mean ms</th></tr>{cells}</table>
<h2>Agent counters</h2><p>PostgreSQL commits +{pg:,} · MySQL explicit commits +{my:,}</p>
<p>Different workloads and transaction definitions. Use these short runs to verify collection only.</p></html>""")
    return out


if __name__ == "__main__":
    print(save(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])))
