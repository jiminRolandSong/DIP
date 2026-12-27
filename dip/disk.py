"""Read-only Linux agent volume snapshot. Copy to a running image via stdin."""

import json
import os
import stat
import time
from pathlib import Path

FILES = {
    "queue.sqlite": "queue",
    "queue.sqlite-wal": "wal",
    "queue.sqlite-shm": "shared_memory",
    "queue.sqlite-journal": "journal",
    "health.json": "health",
    "health.part": "health",
    "owner.lock": "binding",
}


def snapshot(root: Path) -> dict:
    """Report sizes only. Never open files, descend into directories or follow links."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("Expected a volume directory")
    fs = os.statvfs(root)
    sizes = {}
    skipped = 0
    seen = set()
    for index, entry in enumerate(root.iterdir()):
        if index >= 1024:
            raise ValueError("Too many volume entries")
        try:
            info = entry.lstat()
        except FileNotFoundError:
            # Health and rollback journal files can disappear between calls.
            continue
        if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) in seen:
            skipped += 1
            continue
        seen.add((info.st_dev, info.st_ino))
        bucket = sizes.setdefault(
            FILES.get(entry.name, "other"), {"logical_bytes": 0, "allocated_bytes": 0}
        )
        bucket["logical_bytes"] += info.st_size
        bucket["allocated_bytes"] += info.st_blocks * 512
    return {
        "observed": int(time.time()),
        "available_bytes": fs.f_bavail * fs.f_frsize,
        "accounted_bytes": sum(v["allocated_bytes"] for v in sizes.values()),
        "filesystem_used_bytes": (fs.f_blocks - fs.f_bfree) * fs.f_frsize,
        "top_level_files": sizes,
        "skipped_non_regular": skipped,
    }


class DiskLog:
    """Opt-in, best-effort local metadata logging. No new storage or network."""

    def __init__(self, root: Path):
        self.root = root
        self.due = 0.0

    def __call__(self):
        now = time.monotonic()
        if now < self.due:
            return
        self.due = now + 900
        try:
            print(json.dumps({"agent_disk": snapshot(self.root)}), flush=True)
        except (OSError, ValueError):
            # Diagnostics must not stop polling or trigger rapid retries.
            return


if __name__ == "__main__":
    try:
        print(json.dumps(snapshot(Path("/var/lib/dip")), sort_keys=True))
    except (OSError, ValueError):
        raise SystemExit("Agent volume unavailable") from None
