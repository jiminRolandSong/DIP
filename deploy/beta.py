"""Offline private beta estimate. Reads one JSON object from stdin. No cloud access."""

import json
import sys

from dip.origin import public_host

COSTS = ("railway_cents", "other_cents", "additional_cents")
GATES = (
    "trial_ended",
    "isolated",
    "windows_tested",
    "publisher_verified",
    "release_verified",
)
SIZING = ("used_bytes", "quota_bytes", "daily_bytes_per_agent", "agents", "days")


def review(plan: dict) -> dict:
    if type(plan) is not dict or set(plan) != {*COSTS, *SIZING, *GATES, "host"}:
        raise ValueError
    if not isinstance(plan["host"], str) or not public_host(plan["host"]):
        raise ValueError
    if any(type(plan[k]) is not bool for k in GATES):
        raise ValueError
    for k in (*COSTS, *SIZING):
        if (
            type(plan[k]) is not int
            or not (0 if k in COSTS or k == "used_bytes" else 1) <= plan[k] <= 10**15
        ):
            raise ValueError
    if plan["days"] > 7:
        raise ValueError
    total = sum(plan[k] for k in COSTS)
    growth = plan["daily_bytes_per_agent"] * plan["days"]
    projected = plan["used_bytes"] + growth * plan["agents"]
    warning = min(350_000_000, plan["quota_bytes"] * 70 // 100)
    stop = min(400_000_000, plan["quota_bytes"] * 80 // 100)
    issues = [k for k in GATES if not plan[k]]
    if total >= 1300:
        issues.append("budget_stop" if total >= 1500 else "budget_review")
    if projected >= warning:
        issues.append("storage_stop" if projected >= stop else "storage_review")
    return {
        "decision": "hold" if issues else "ready_for_owner_review",
        "issues": issues,
        "monthly_cents": total,
        "expected_slots": 5760 * plan["agents"] * plan["days"],
        "projected_bytes": projected,
        "agents_below_storage_warning": max(
            0, (warning - 1 - plan["used_bytes"]) // growth
        ),
    }


def main():
    try:
        raw = sys.stdin.buffer.read(8193)
        if len(raw) > 8192:
            raise ValueError
        result = review(json.loads(raw))
        print(json.dumps(result))
        if result["issues"]:
            sys.exit(1)
    except (ValueError, RecursionError):
        sys.exit("Hold. Supply the complete bounded beta estimate.")


if __name__ == "__main__":
    main()
