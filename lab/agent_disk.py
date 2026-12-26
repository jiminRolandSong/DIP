"""Read-only Linux agent volume snapshot. Copy to a running image via stdin."""

import json
import os
import stat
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
    for entry in root.iterdir():
        try:
            info = entry.lstat()
        except FileNotFoundError:
            # Health and rollback journal files can disappear between calls.
            continue
        if not stat.S_ISREG(info.st_mode):
            skipped += 1
            continue
        bucket = sizes.setdefault(
            FILES.get(entry.name, "other"), {"logical_bytes": 0, "allocated_bytes": 0}
        )
        bucket["logical_bytes"] += info.st_size
        bucket["allocated_bytes"] += info.st_blocks * 512
    return {
        "filesystem_used_bytes": (fs.f_blocks - fs.f_bfree) * fs.f_frsize,
        "top_level_files": sizes,
        "skipped_non_regular": skipped,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(snapshot(Path("/var/lib/dip")), sort_keys=True))
    except (OSError, ValueError):
        raise SystemExit("Agent volume unavailable") from None
