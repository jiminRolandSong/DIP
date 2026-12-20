"""Compare ephemeral queue IDs with both receiver histories. Export counts only."""

import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import mkdtemp

PROFILES = {"smoke": (45, 75), "full": (600, 300)}


def queue(root: Path, site: str) -> set[str]:
    path = root / f"queue-{site}" / "queue.sqlite"
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if db.execute("SELECT dropped FROM owner").fetchall() != [(0,)]:
            raise ValueError("Agent discarded samples or lost its binding")
        return {row[0] for row in db.execute("SELECT id FROM packet")}


def verify(history: str, pending: set[str], profile: str, start: int, end: int) -> dict:
    normal, outage = PROFILES[profile]
    cut = start + normal
    restore = cut + outage
    if start % 15 or end % 15 or not restore + 15 <= end <= restore + 360:
        raise ValueError("Invalid trial window")
    if len(pending) != outage // 15:
        raise ValueError("Unexpected queue depth")
    expected = set(range(start, end, 15))
    seen: dict[str, set[int]] = {"remote-a": set(), "remote-b": set()}
    recovered = set()
    events = set()
    last = restore
    for line in history.splitlines():
        site, bucket, event, status, arrival = line.split("|")
        slot, received = int(bucket), int(arrival)
        if (
            site not in seen
            or slot in seen[site]
            or not event
            or event in events
            or status != "available"
            or received < slot
        ):
            raise ValueError("Unexpected, duplicate or unavailable sample")
        seen[site].add(slot)
        events.add(event)
        if site == "remote-a" and cut <= slot < restore:
            if received < restore:
                raise ValueError("Unexpected delivery while isolated")
            recovered.add(event)
            last = max(last, received)
        elif received >= slot + 15:
            raise ValueError("Late delivery outside the isolated interval")
    if recovered != pending or any(slots != expected for slots in seen.values()):
        raise ValueError("Incomplete history or mismatched replay")
    return {
        "topology": "single-host-docker",
        "profile": profile,
        "start_utc": datetime.fromtimestamp(start, UTC).isoformat(),
        "baseline_seconds": normal,
        "scheduled_outage_seconds": outage,
        "complete_slots_per_site": len(expected),
        "replayed_samples": len(recovered),
        "last_backfill_seconds_from_scheduled_restore": last - restore,
    }


def main() -> int:
    action, folder, *args = sys.argv[1:]
    root = Path(folder)
    before = root / "before"
    backlog = root / "pending"
    ids = queue(root, "a")
    if action == "snapshot":
        if len(ids) != 3:
            raise ValueError(
                f"Expected three samples before replacement, got {len(ids)}"
            )
        before.write_text("\n".join(ids))
    elif action == "pending":
        if not set(before.read_text().splitlines()) < ids:
            raise ValueError("Replacement failed to retain and extend the queue")
        backlog.write_text("\n".join(ids))
    elif action == "drained":
        return int(bool(ids or queue(root, "b")))
    elif action == "report":
        profile, start, end = args
        if ids or queue(root, "b"):
            raise ValueError("Undelivered samples")
        result = verify(
            (root / "history").read_text(),
            set(backlog.read_text().splitlines()),
            profile,
            int(start),
            int(end),
        )
        Path("measurements").mkdir(exist_ok=True)
        dest = Path(mkdtemp(prefix="trial-", dir="measurements")) / "report.json"
        dest.write_text(json.dumps(result, indent=2) + "\n")
        print(dest, result)
    else:
        raise ValueError("Unknown trial phase")
    return 0


if __name__ == "__main__":
    sys.exit(main())
