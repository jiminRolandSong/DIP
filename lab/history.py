"""Check live recovery on the disposable Compose project from lab/check.sh."""

import json
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import urlopen


def get(path: str) -> dict:
    with urlopen(f"http://{sys.argv[1]}/api/v1/{path}", timeout=12) as response:
        return json.load(response)


def verify(scenario: str) -> bool:
    if scenario == "storage_down":
        try:
            get("metrics")
        except HTTPError as error:
            return error.code == 503
        return False
    page = get("metrics?limit=100")
    rows = page["items"]
    assert rows
    assert len({r["slot_utc"] for r in rows}) == len(rows)
    last = rows[-1]
    if scenario == "source_down":
        if last["quality"]["transactions"] == "available":
            return False
        assert last["commits_per_s"] is None and last["active_count"] is None
        return True
    if scenario == "full":
        return (
            last["quality"].get("statements") == "available"
            and last["active_count"] is not None
        )
    if scenario == "restart":
        return any(
            row["rate_reason"] == "restart" and row["commits_per_s"] is None
            for row in rows
        )
    if scenario == "source_back":
        return any(
            i > 0
            and rows[i - 1]["quality"]["transactions"] != "available"
            and r["rate_reason"] == "gap"
            for i, r in enumerate(rows)
        )
    if scenario == "storage_back":
        if not any(
            i > 0
            and rows[i - 1]["quality"]["transactions"] == "available"
            and r["rate_reason"] == "gap"
            for i, r in enumerate(rows)
        ):
            return False
        first = get("metrics?limit=1")
        second = get("metrics?cursor=" + first["next_cursor"])
        assert first["end"] == second["end"]
        assert first["items"][0]["slot_utc"] < second["items"][0]["slot_utc"]
        return True
    raise ValueError(scenario)


if __name__ == "__main__":
    deadline = monotonic() + 70
    while not verify(sys.argv[2]):
        if monotonic() > deadline:
            raise TimeoutError(sys.argv[2])
        sleep(1)
    print("Verified history", sys.argv[2])
