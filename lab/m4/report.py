"""Render allowlisted measurements only. Keep unprocessed runs off Git."""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from statistics import median


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def p95(samples: list[float]) -> float:
    return round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 3)


def resources(folder: Path, start: int, service: str) -> dict:
    values = [
        r
        for r in records(folder / "resources.jsonl")
        if r["service"] == service and start <= r["at"] < start + 600
    ]
    if len(values) < 2:
        raise ValueError("insufficient process measurements")
    first, last = values[0], values[-1]
    return {
        "mean_cores": round(
            (last["cpu_s"] - first["cpu_s"]) / (last["at"] - first["at"]), 4
        ),
        "peak_pss_mib": round(max(row["pss_kib"] for row in values) / 1024, 2),
        "observations": len(values),
    }


def phase(folder: Path, label: str) -> dict:
    start = int((folder / (label + ".start")).read_text())
    log = records(folder / (label + ".runner"))
    return {
        "start": datetime.fromtimestamp(start, UTC).isoformat(),
        "end": log[-1]["utc"],
        "calls": log[-1]["counts"],
        "tps": round(log[-1]["tps"], 4),
        **{svc: resources(folder, start, svc) for svc in ("target", "store")},
    }


def timings(folder: Path, label: str) -> list[float]:
    rows = [x for x in records(folder / (label + ".polls")) if "wall_ms" in x]
    if len({r["slot"] for r in rows}) != (40 if label == "on" else 33) or any(
        r["errors"] for r in rows
    ):
        raise ValueError("incomplete poll run")
    return [r["wall_ms"] for r in rows]


def scenario(folder: Path, mode: str) -> dict:
    rows = records(folder / (mode + ".runner"))
    polls = timings(folder, mode)
    calls = [r["calls"] for r in rows if "calls" in r]
    if (
        rows[-1]["holders"]
        or len(calls) != 9
        or any(n != 120 for n in calls[:6] + calls[7:])
    ):
        raise ValueError("check client recovery")
    return {
        "runner_calls": calls,
        "holders": rows[-1]["holders"],
        "start": datetime.fromtimestamp(
            int((folder / (mode + ".start")).read_text()), UTC
        ).isoformat(),
        "end": rows[-1]["utc"],
        "holder_events": [r["utc"] for r in rows if "holder" in r],
        "p95_ms": p95(polls),
        "assessment": records(folder / "result.jsonl"),
    }


def summarize(root: Path) -> dict:
    results = []
    failed = []
    losses = []
    polls = []
    for path in sorted(root.glob("*-dipm4-*")):
        mode, n, *_ = path.name.split("-")
        base = {
            "mode": mode,
            "trial": int(n),
            "commit": (path / "commit").read_text().strip(),
        }
        if not (path / "exit").exists():
            raise ValueError("experiment still running")
        if int((path / "exit").read_text()):
            failed.append(
                {
                    **base,
                    "exit": int((path / "exit").read_text()),
                    "events": [
                        item
                        for file in sorted(path.glob("*.runner"))
                        + sorted(path.glob("*.jsonl"))
                        if file.name != "resources.jsonl"
                        for item in records(file)
                        if "warm_ms" not in item
                    ],
                }
            )
            continue
        if mode == "pair":
            off, on = phase(path, "off"), phase(path, "on")
            times = timings(path, "on")
            polls.extend(times)
            loss = 100 * (1 - on["tps"] / off["tps"])
            losses.append(loss)
            base.update(on=on, off=off, loss_pct=round(loss, 3), poll_p95_ms=p95(times))
        elif mode == "history":
            base.update(
                results=[
                    {k: v for k, v in row.items() if k != "warm_ms"}
                    for row in records(path / "history.jsonl")
                ]
            )
        elif mode == "sweep":
            base.update(
                events=records(path / "sweep.runner"),
                observations=records(path / "sweep.polls"),
            )
        elif mode != "smoke":
            base.update(scenario(path, mode))
        results.append(base)
    return {
        "runs": results,
        "failed": failed,
        "median_loss_pct": round(median(losses), 3) if losses else None,
        "poll_p95_ms": p95(polls) if polls else None,
        "polls": len(polls),
    }


if __name__ == "__main__":
    print(json.dumps(summarize(Path("measurements")), indent=2))
