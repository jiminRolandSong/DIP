"""Render allowlisted measurements only. Keep unprocessed runs off Git."""

import json
import math
import subprocess
import sys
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
    expected = 40 if label == "on" else 33
    if (
        len(rows) != expected
        or len({r["slot"] for r in rows}) != expected
        or any(r["errors"] for r in rows)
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
        or (mode != "lock" and calls[6] != (360 if mode == "volume" else 120))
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
    settings = {}

    def read_limit(name: str) -> str | None:
        file = Path("/sys/fs/cgroup") / name
        return file.read_text().strip() if file.is_file() else None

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
        if mode in ("pair", "control", "volume", "lock"):
            path_to_log = path / (("on" if mode == "pair" else mode) + ".polls")
            polls_meta = records(path_to_log)
            settings = polls_meta[2]
            settings.pop("utc")
            settings["server_version_num"] = polls_meta[1]["version"]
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
            try:
                base.update(scenario(path, mode))
            except ValueError as exc:
                failed.append({**base, "reason": str(exc)})
                continue
        results.append(base)
    return {
        "environment": {
            "collector": settings,
            "postgres": Path("compose.pg18.yaml")
            .read_text()
            .splitlines()[0]
            .split()[-1],
            "image": subprocess.check_output(
                ["docker", "image", "inspect", "dip-m4-local", "--format", "{{.Id}}"],
                text=True,
            ).strip(),
            "cpu_max": read_limit("cpu.max"),
            "memory_max": read_limit("memory.max"),
            "roles": [
                "workload",
                "observer + pg_read_all_stats (temporary)",
                "runtime",
            ],
            "seed": 42,
            "orders": 100000,
            "pg_stat_statements.track": "top",
            "phase_seconds": 600,
            "cpu_model": next(
                (
                    line.partition(":")[2].strip()
                    for line in Path("/proc/cpuinfo").read_text().splitlines()
                    if line.startswith("model name")
                ),
                None,
            ),
            "unpaced_clients": 4,
            "statement_timeout_s": 45,
            "holder_idle_timeout_s": 50,
        },
        "runs": results,
        "failed": failed,
        "median_loss_pct": round(median(losses), 3) if losses else None,
        "poll_p95_ms": p95(polls) if polls else None,
        "polls": len(polls),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("measurements")
    report = summarize(root)
    print(json.dumps(report, indent=2))
    if report["failed"]:
        sys.exit(1)
