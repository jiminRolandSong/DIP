"""Sample PostgreSQL processes when rootless Docker reports the parent cgroup."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

READ = r"""
awk '$2=="(postgres)" {ticks+=$14+$15+$16+$17} END{print ticks}' /proc/[0-9]*/stat
awk '/^Pss:/ {total+=$2} END{print total}' /proc/[0-9]*/smaps_rollup
getconf CLK_TCK
"""


def record(directory: Path) -> None:
    name = directory.name.split("-", 2)[2]
    if not re.fullmatch("dipm4-[0-9a-f]{16}", name):
        raise ValueError("project")
    for service in ("target", "store"):
        result = subprocess.run(
            [
                "docker",
                "exec",
                "-u",
                "postgres",
                f"{name}-{service}-1",
                "sh",
                "-c",
                READ,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode or len(result.stdout.split()) != 3:
            continue
        ticks, kib, hz = map(int, result.stdout.split())
        with (directory / "resources.jsonl").open("a") as f:
            print(
                json.dumps(
                    {
                        "at": time.time(),
                        "service": service,
                        "cpu_s": ticks / hz,
                        "pss_kib": kib,
                    }
                ),
                file=f,
            )


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("measurements")
    for _ in range(60):
        active = [d for d in root.glob("pair-*") if not (d / "exit").exists()]
        if not active:
            break
        for d in active:
            record(d)
        time.sleep(28)
