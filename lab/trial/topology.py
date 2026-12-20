"""Verify only lab network memberships, without reading container environments."""

import json
import re
import subprocess
import sys


def check(prefix: str) -> None:
    if not re.fullmatch("dip-resume-[0-9a-f]{12}", prefix):
        raise ValueError("Expected disposable resume lab")
    pairs = {
        "a": {"live-a", "lab"},
        "b": {"live-b", "mysql"},
        "uplink-a": {"live-a", "receiver"},
        "uplink-b": {"live-b", "receiver"},
        "store": {"receiver", "telemetry"},
    }
    networks = json.loads(
        subprocess.check_output(
            ["docker", "network", "inspect", *(f"{prefix}-{key}" for key in pairs)]
        )
    )
    if len(networks) != len(pairs):
        raise ValueError("Missing network")
    for network in networks:
        members = pairs.pop(network["Name"].removeprefix(prefix + "-"))
        if (
            not network["Internal"]
            or network["Driver"] != "bridge"
            or {c["Name"] for c in network["Containers"].values()}
            != {f"{prefix}-{member}" for member in members}
        ):
            raise ValueError("Unexpected network membership")


if __name__ == "__main__":
    check(sys.argv[1])
