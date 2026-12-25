"""Summarize one local trial of the hosted demo from stored samples.

The scenario calendar is only the expected answer. Signals come from the same
rules as the workspace, applied to every complete six-minute window.
"""

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

from dip.performance import WINDOW, analyze
from dip.query_advisor import advise
from dip.schedule import at, parse
from dip.telemetry import history


def bounds(phases, end: int) -> tuple[int, str]:
    phase = at(phases, end)
    return phase.index, phase.name


def judge(rows: list[dict], phases) -> list[dict]:
    """One line per evaluable window, with the phase of its last minute."""
    by_slot = {r["slot"]: r for r in rows}
    lines = []
    for end in sorted(by_slot):
        window = [by_slot[s] for s in range(end - WINDOW, end + 1, 15) if s in by_slot]
        if len(window) != WINDOW // 15 + 1:
            continue
        report = analyze(window, end)
        # The rule text needs no model. Keep the trial independent of one.
        with patch("dip.query_advisor.rank", return_value=None):
            answer = advise(report, "investigate")
        lines.append(
            {
                "end": end,
                "phase": bounds(phases, end),
                "minute": {bounds(phases, end - s)[1] for s in range(0, 60, 15)},
                "status": report["assessment"]["status"],
                "signals": sorted({f["code"] for f in report["findings"]}),
                "copilot": answer["message"],
            }
        )
    return lines


def main() -> None:
    out, schedule = Path(sys.argv[1]), sys.argv[2]
    phases = parse(schedule)
    rows = [
        json.loads(line)
        for line in (out / "samples.jsonl").read_text().split("\n")
        if line
    ]
    print(f"samples {len(rows)}")
    rates = defaultdict(lambda: defaultdict(list))
    for row in history([dict(r) for r in rows]):
        p = row["payload"]
        group = rates[bounds(phases, row["slot"])]
        group["tps"].append(row["commits_per_s"])
        group["rollbacks"].append(row["rollbacks_per_s"])
        group["active"].append(p["active"])
        group["waits"].append(p["waits"])
    judged = defaultdict(list)
    for line in judge(rows, phases):
        # Only windows whose whole last minute lies in one phase are expected
        # to describe that phase.
        if len(line["minute"]) == 1:
            judged[line["phase"]].append(line)
    print("phase | mean tps | max active | max waiting | windows | signals | copilot")
    for key in sorted(rates):
        group, lines = rates[key], judged[key]
        tps = [v for v in group["tps"] if v is not None]
        signals = Counter(s for line in lines for s in line["signals"] or ["none"])
        insufficient = sum(line["status"] == "insufficient" for line in lines)
        said = Counter(line["copilot"] for line in lines)
        print(
            f"{key[0]} {key[1]} | {statistics.fmean(tps):.2f} | "
            f"{max(v or 0 for v in group['active'])} | {max(v or 0 for v in group['waits'])} | "
            f"{len(lines)} ({insufficient} insufficient) | {dict(signals)} | {dict(said)}"
        )
    for name in ("stats.csv", "sizes.csv"):
        with (out / name).open() as file:
            table = list(csv.DictReader(file))
        if name == "sizes.csv":
            print("sizes first", table[0], "last", table[-1])
            continue
        for service in sorted({r["service"] for r in table}):
            use = [r for r in table if r["service"] == service]
            elapsed = float(use[-1]["at"]) - float(use[0]["at"])
            cpu = (int(use[-1]["cpu_ns"]) - int(use[0]["cpu_ns"])) / 1e9 / elapsed
            line = f"{service} mean vCPU {cpu:.4f}"
            for key in ("memory", "own"):
                size = [int(r[key]) / 1e6 for r in use]
                line += (
                    f" | {key} MB first {size[0]:.1f} mean {statistics.fmean(size):.1f}"
                    f" max {max(size):.1f} last {size[-1]:.1f}"
                )
            print(line)
    for line in (out / "workload.jsonl").read_text().splitlines():
        if "result" in (event := json.loads(line)):
            print(event)
    print((out / "requests.json").read_text())


if __name__ == "__main__":
    main()
