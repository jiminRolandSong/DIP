"""Show allocated bytes before cleanup. Delete at most one batch per table on explicit request."""

import argparse
import json

import sqlalchemy as sa

from dip.adapters.storage import maintain
from dip.config import managed_store


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--days", type=int, choices=range(3, 8), default=7)
    parser.add_argument("--budget-mb", type=int, default=500)
    args = parser.parse_args()
    if args.budget_mb < 1:
        parser.error("Expected a positive storage budget")
    engine = sa.create_engine(
        managed_store("dip_maintenance"), poolclass=sa.NullPool, hide_parameters=True
    )
    try:
        with engine.begin() as conn:
            result = maintain(conn, args.days, args.apply)
        budget = args.budget_mb * 1_000_000
        result.update(
            budget_bytes=budget, warning=result["database_bytes"] >= budget * 0.8
        )
        print(json.dumps(result, sort_keys=True))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
