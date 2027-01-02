"""Read-only M23.5 check of an approved public staging Worker. No credentials."""

import argparse
import json
import math
import re
import time
from http.client import HTTPException, HTTPSConnection

# Newest entries the gateway serves for each log. See dip/gateway.py.
LOGS = {"queries": 6, "incidents": 20, "details": 8, "outages": 10}


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def read(host: str, path: str, status: int, mime: str = "") -> bytes:
    conn = HTTPSConnection(host, timeout=8)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        require(response.status == status, f"{path} returned HTTP {response.status}")
        if status == 404:
            require(response.getheader("X-DIP-Ingress") == "1", "Unexpected 404 origin")
            return b""
        require(response.headers.get_content_type() == mime, "Unexpected media type")
        require(
            "no-store"
            in [
                v.strip()
                for v in response.headers.get("Cache-Control", "").lower().split(",")
            ],
            "Missing no-store",
        )
        limit = 8192 if mime == "application/json" else 65536
        data = response.read(limit + 1)
        require(0 < len(data) <= limit, "Invalid response size")
        return data
    finally:
        conn.close()


def latest(data: bytes) -> tuple[int, int]:
    view = json.loads(data)
    require(
        isinstance(view, dict)
        and set(view)
        - {"quiet", "clock", "limited", "review", "week", "measured", "comparisons"}
        == {"heartbeat", "agent", "points", "schedule", "since", *LOGS},
        "Unexpected feed fields",
    )
    require(
        all(isinstance(view[k], list) and len(view[k]) <= n for k, n in LOGS.items()),
        "Unexpected log size",
    )
    if "quiet" in view:
        require(
            type(view["quiet"]) is int and 1 <= view["quiet"] <= 4,
            "Unexpected quiet window",
        )
    if "clock" in view:
        require(view["clock"] in ("relative", "unstable"), "Unexpected clock state")
    since = view["since"]
    require(type(since) is int and since >= 0, "Missing log start")
    beat, agent, points = view["heartbeat"], view["agent"], view["points"]
    require(type(beat) is int and 0 <= beat < 45, "Missing or stale heartbeat")
    require(
        isinstance(agent, list)
        and len(agent) == 4
        and agent[0] == "available"
        and agent[3] is False,
        "Agent unavailable",
    )
    require(isinstance(points, list) and len(points) >= 2, "Wait for two samples")
    point = points[-1]
    require(isinstance(point, list) and len(point) == 7, "Invalid point")
    age, commits = point[0], point[3]
    require(type(age) is int and 0 <= age < 45, "Stale sample")
    require(
        type(commits) in (int, float) and 0 <= commits < math.inf, "Missing commit rate"
    )
    return beat, age


def check(host: str) -> None:
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    require(
        bool(re.fullmatch(rf"{label}\.{label}\.workers\.dev", host)),
        "Expected a workers.dev hostname only",
    )
    require(b"DIP" in read(host, "/", 200, "text/html"), "Missing dashboard")
    read(host, "/live.json?check=1", 404)
    first = latest(read(host, "/live.json", 200, "application/json"))
    time.sleep(22)
    second = latest(read(host, "/live.json", 200, "application/json"))
    # A 15-second poll can return identical ages. Offset by seven seconds.
    for before, after in zip(first, second, strict=True):
        require(
            before != after and before + 22 - after >= 10,
            "Feed did not advance. Retry after one minute",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    try:
        check(parser.parse_args().host)
    except (OSError, HTTPException, ValueError, RecursionError) as exc:
        # Never print response bodies or network exception details.
        parser.exit(
            1,
            f"Live check failed: {exc if type(exc) is ValueError else type(exc).__name__}\n",
        )
    print("Dashboard, route rejection, heartbeat and sample progression passed.")


if __name__ == "__main__":
    main()
