"""Compare surviving files and process write accounting on disposable queues."""

import json
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from dip.hosted import Reporter
from dip.spool import Spool
from dip.telemetry import Sample
from lab.agent_disk import snapshot
from lab.physical_trial import frames
from tests.test_performance import incident


def written():
    for line in Path("/proc/self/io").read_text().splitlines():
        if line.startswith("write_bytes:"):
            return int(line.split()[1])
    raise RuntimeError("Missing Linux process accounting")


def replay(root, mode, cycles=240):
    queue = Spool(root, "synthetic")
    report = Reporter(root)
    start = written()
    sample = incident()[0]["payload"]
    keys = [str(uuid4()) for _ in range(30)]
    events = [uuid4() for _ in range(cycles)]
    try:
        for i, row in zip(range(cycles), frames(6, sample, keys, events)):
            p = row["payload"]
            p["observed"] = p["target_time"] = int(time.time())
            if mode != "health":
                queue.put(Sample.model_validate_json(json.dumps(p)))
                queue.drain(lambda _: 503 if mode == "outage" else 201)
                queue.stats()
            if mode != "queue":
                report({"accepted": mode != "outage"})
        return {
            "mode": mode,
            "queued": queue.stats()[0],
            "write_bytes": written() - start,
            "files": snapshot(root)["top_level_files"],
        }
    finally:
        queue.db.close()


if __name__ == "__main__":
    for mode in ("health", "queue", "both", "outage"):
        with tempfile.TemporaryDirectory() as d:
            print(json.dumps(replay(Path(d), mode)))
