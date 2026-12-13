"""Check the committed decision against the actual inputs and negative replays."""

from dataclasses import asdict, replace
from datetime import UTC, datetime

import sqlalchemy as sa

from dip.analysis import BASE, CURRENT, assess, problem, summarize
from dip.evaluations import frames
from dip.repository import assessment, evidence, finding, repository, target

from .common import cli, connect, emit, endpoint


def review(mode: str, when: str, offset: str, duration: str) -> None:
    with connect("runtime"):
        pass
    end = datetime.fromtimestamp(int(when) + 420, UTC)
    engine = repository(endpoint("runtime"))
    with engine.connect() as conn:
        tid = conn.scalar(sa.select(target.c.id).where(target.c.alias == "primary"))
        rows = frames(conn, tid, end - BASE - CURRENT, end + 2 * CURRENT)
        issue = problem(rows, end - BASE - CURRENT, end + 2 * CURRENT)
        if issue:
            emit(issue=issue)
            raise ValueError("invalid interval")
        # Exactly one recurring workload statement has two calls per second.
        baseline = rows[:21]
        candidates = [
            g
            for g in rows[0].groups
            if (summary := summarize(baseline, g)) and 590 <= summary.calls <= 610
        ]
        if len(candidates) != 1:
            emit(candidates=len(candidates))
            raise ValueError("ambiguous update")
        gid = candidates[0]
        windows = [
            summarize(group, gid)
            for group in (baseline, rows[20:25], rows[24:29], rows[28:])
        ]
        result = conn.execute(
            sa.select(assessment).where(assessment.c.end_at == end)
        ).one()
        hits = conn.execute(
            sa.select(finding).where(finding.c.assessment_id == result.id)
        ).all()
        codes = sorted(h.rule_code for h in hits)
        counts = [
            conn.scalar(
                sa.select(sa.func.count())
                .select_from(evidence)
                .where(evidence.c.finding_id == h.id)
            )
            for h in hits
        ]
        emit(
            mode=mode,
            offset=int(offset),
            duration=int(duration),
            end=end.isoformat(),
            windows=[asdict(w) if w else None for w in windows],
            status=result.result["status"],
            rules=codes,
            evidence=counts,
        )
        original = rows[:25]
        status, replayed = assess(original, end)
        if status != result.result or replayed != {
            (h.group_id, h.rule_code): h.details for h in hits
        }:
            raise RuntimeError("replay")
        if mode == "lock":
            anonymous = [
                replace(
                    r, groups={g: replace(p, waits=None) for g, p in r.groups.items()}
                )
                for r in original
            ]
            _, without = assess(anonymous, end)
            missing = original.copy()
            missing[22] = replace(
                missing[22], quality={"statements": "unavailable"}, groups={}
            )
            incomplete, false_hits = assess(missing, end)
            emit(no_identity=sorted(code for _, code in without), missing=incomplete)
            if (
                (gid, "possible_lock_contention") in without
                or false_hits
                or incomplete["status"] != "insufficient"
            ):
                raise RuntimeError("false positive")
        if any(c != 25 for c in counts) or any(h.group_id != gid for h in hits):
            raise RuntimeError("unrelated group")
        if any(w is None or abs(w.calls - 120) > 2 for w in windows[2:]):
            raise RuntimeError("recovery")
        expected = {
            "control": [],
            "volume": ["volume"],
            "lock": ["possible_lock_contention", "slowdown"],
        }
        if duration == "35" and (
            codes != expected[mode] or status["status"] == "insufficient"
        ):
            raise RuntimeError("scenario")
    engine.dispose()


if __name__ == "__main__":
    cli(review)
