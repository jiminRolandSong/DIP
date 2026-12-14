"""Process-local Prometheus exposition. No database or request-derived labels."""

from time import monotonic

from fastapi import Request, Response

from dip.collector import Collector


def exposition(worker: Collector, now: float) -> str:
    success = worker.last_commit
    age = now - success[0] if success else None
    lines = [
        "# HELP dip_collector_fresh A usable poll committed within 30 seconds.",
        "# TYPE dip_collector_fresh gauge",
        f"dip_collector_fresh {int(age is not None and 0 <= age <= 30)}",
        "# HELP dip_collector_failures_total Collection or maintenance failures since process start.",
        "# TYPE dip_collector_failures_total counter",
        f"dip_collector_failures_total {worker.failures}",
    ]
    if success and age is not None:
        lines.extend(
            [
                "# HELP dip_collector_last_success_age_seconds Time since last usable poll commit.",
                "# TYPE dip_collector_last_success_age_seconds gauge",
                f"dip_collector_last_success_age_seconds {max(0.0, age):.6f}",
                "# HELP dip_collector_last_success_duration_seconds Last usable poll through commit, excluding analysis.",
                "# TYPE dip_collector_last_success_duration_seconds gauge",
                f"dip_collector_last_success_duration_seconds {success[1]:.6f}",
            ]
        )
    return "\n".join(lines) + "\n"


async def scrape(request: Request) -> Response:
    worker = getattr(request.app.state, "collector", None)
    if worker is None:
        return Response(status_code=503)
    return Response(
        exposition(worker, monotonic()),
        media_type="text/plain; version=0.0.4; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )
