"""Render private staging settings for offline review. No secret values or network."""

import json
import re
import sys

from deploy.candidate import unique
from dip.cloud_workspace import check_store_assignment
from dip.origin import WORKSPACE_HOST


def render(plan: dict) -> dict:
    if type(plan) is not dict or set(plan) != {
        "private_ref",
        "demo_ref",
        "workspace_ref",
        "receiver_ref",
        "pooler",
    }:
        raise ValueError
    private = plan["private_ref"]
    for key in ("workspace_ref", "receiver_ref"):
        check_store_assignment(private, plan["demo_ref"], plan[key])
    pooler = plan["pooler"]
    if not isinstance(pooler, str) or not re.fullmatch(
        r"aws-[0-9]+-ap-northeast-2\.pooler\.supabase\.com", pooler
    ):
        raise ValueError
    common = {
        "DIP_CLOUD": "1",
        "DIP_STORE_PROFILE": "supabase-session",
        "DIP_SUPABASE_REF": private,
        "STORE_HOST": pooler,
        "STORE_PORT": "5432",
    }
    return {
        "dip-workspace": {
            "settings": common
            | {
                "PORT": "8443",
                "DIP_WORKSPACE_HOST": WORKSPACE_HOST,
                "DIP_PRIVATE_STORE_REF": private,
                "DIP_DEMO_STORE_REF": plan["demo_ref"],
            },
            "sealed_inputs": [
                "WORKSPACE_PASSWORD",
                "DIP_CA_PEM",
                "DIP_WORKSPACE_CERT_PEM",
                "DIP_WORKSPACE_KEY_PEM",
                "DIP_RECEIVER_CA_PEM",
            ],
        },
        "dip-receiver": {
            "settings": common
            | {
                "PORT": "9443",
                "DIP_RECEIVER_ORIGIN": "https://dip-receiver.railway.internal:9443",
            },
            "sealed_inputs": [
                "RECEIVER_PASSWORD",
                "DIP_CA_PEM",
                "DIP_RECEIVER_CERT_PEM",
                "DIP_RECEIVER_KEY_PEM",
            ],
        },
        "dip-tunnel": {
            "settings": {},
            "sealed_inputs": ["TUNNEL_TOKEN", "DIP_WORKSPACE_CA_PEM"],
        },
    }


def main():
    try:
        raw = sys.stdin.buffer.read(4097)
        if len(raw) > 4096:
            raise ValueError
        result = render(json.loads(raw, object_pairs_hook=unique))
    except (ValueError, TypeError, RecursionError):
        sys.exit(
            "Hold. Check private assignments and the Seoul session pooler. Never include credentials."
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
