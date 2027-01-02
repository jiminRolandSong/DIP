"""Workload calendar shared by the generator and the live view. Pure, no I/O.

Phases follow UTC, so a restarted generator resumes the phase that the clock
is in. The live view uses the same calendar only as a labelled expectation.
"""

import re
from dataclasses import dataclass

NAMES = ("baseline", "surge", "recovery", "latency", "contention", "idle")
# The query rules compare one minute with the previous five. Six quiet minutes
# before every disturbance keep that comparison complete.
DEFAULT = (
    "baseline:8,surge:2,recovery:6,latency:2,recovery:6,contention:2,recovery:6,idle:8"
)
# The continuous demo. One disturbance each quarter of an hour and no idle phase,
# so a restart of the load never looks like a surge.
DEMO = "baseline:13,surge:2,recovery:13,latency:2,recovery:13,contention:2"


@dataclass(frozen=True)
class Phase:
    name: str
    left: int  # Whole seconds until the next phase, at least 1.
    cycle: int  # Number of completed cycles since the Unix epoch.
    index: int


def parse(value: str) -> tuple[tuple[str, int], ...]:
    """Minutes per phase. Bounds keep a typo from becoming a long disturbance."""
    phases = []
    for item in value.split(","):
        match = re.fullmatch("([a-z]+):([1-9][0-9]?)", item)
        if not match or match[1] not in NAMES:
            raise ValueError("invalid schedule")
        name, minutes = match[1], int(match[2])
        if minutes > (5 if name in {"surge", "latency", "contention"} else 30):
            raise ValueError("phase too long")
        phases.append((name, minutes * 60))
    if len(phases) > 16:
        raise ValueError("too many phases")
    return tuple(phases)


def at(phases: tuple[tuple[str, int], ...], now: float) -> Phase:
    total = sum(seconds for _, seconds in phases)
    cycle, offset = divmod(int(now), total)
    for index, (name, seconds) in enumerate(phases):
        if offset < seconds:
            return Phase(name, seconds - offset, cycle, index)
        offset -= seconds
    raise AssertionError("unreachable")
