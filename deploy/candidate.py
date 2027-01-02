"""Offline review of one private Windows release and bounded beta budget."""

import argparse
import json
import re
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature

from deploy.beta import review
from dip.cloud_workspace import check_store_assignment, installer
from dip.origin import WORKSPACE_HOST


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
    renewal = 0
    rollback = True
    if plan.get("host") == WORKSPACE_HOST:
        check_store_assignment(
            plan.pop("private_ref", None),
            plan.pop("demo_ref", None),
            plan.pop("configured_ref", None),
        )
        annual = plan.pop("domain_annual_cents", None)
        rollback = plan.pop("rollback_rehearsed", None)
        if (
            type(annual) is not int
            or not 0 < annual <= 10**15
            or type(rollback) is not bool
        ):
            raise ValueError
        renewal = (annual + 11) // 12
    # Validate input types before adding the domain share (bool is an int subclass).
    result = review(plan | {"release_verified": True})
    if renewal:
        result = review(
            plan
            | {"release_verified": True, "other_cents": plan["other_cents"] + renewal}
        )
        result["domain_monthly_cents"] = renewal
        if not rollback:
            result["issues"].append("rollback_rehearsal")
            result["decision"] = "hold"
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
