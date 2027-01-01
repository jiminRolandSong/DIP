"""Offline review of one private Windows release and bounded beta budget."""

import argparse
import json
import re
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature

from deploy.beta import review
from dip.cloud_workspace import installer


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def assess(raw: bytes, folder: Path) -> dict:
    if len(raw) > 8192:
        raise ValueError
    plan = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(plan, dict):
        raise TypeError
    expected = plan.pop("installer_sha256", None)
    if not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError
    # Derive detached verification from the exact artifact, never a checklist flag.
    if "release_verified" in plan:
        raise ValueError
    result = review(plan | {"release_verified": True})
    release = installer(plan["host"], folder)
    if not release or release[0] != expected:
        raise ValueError
    return result | {
        "installer_sha256": expected,
        "installer_bytes": len(release[1]),
        "remaining_to_budget_review_cents": max(0, 1300 - result["monthly_cents"]),
        "remaining_to_budget_stop_cents": max(0, 1500 - result["monthly_cents"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        result = assess(sys.stdin.buffer.read(8193), args.folder)
    except (TypeError, ValueError, OSError, RecursionError, InvalidSignature):
        sys.exit(
            "Hold. Check the estimate, approved digest, host, key and signed files."
        )
    print(json.dumps(result))
    if result["issues"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
