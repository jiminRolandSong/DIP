"""The model can choose emphasis, never the diagnosis, values or citations."""

from typing import Literal

from dip.copilot import rank

Topic = Literal["investigate", "latency", "volume", "locks"]
TOPICS = {
    "investigate": "What changed?",
    "latency": "Why slower?",
    "volume": "More calls?",
    "locks": "Lock pressure?",
}
LABELS = {
    "slowdown": "Execution time increased",
    "volume": "Call volume increased",
    "possible_lock_contention": "Possible lock contention",
}
FILTER = {
    "latency": "slowdown",
    "volume": "volume",
    "locks": "possible_lock_contention",
}


def advise(report: dict, topic: Topic) -> dict:
    status = report["assessment"]
    if status["status"] == "insufficient":
        return {
            "source": "insufficient",
            "message": "No diagnosis · " + status["reason"].replace("_", " "),
        }
    candidates = [
        f
        for f in report["findings"]
        if topic == "investigate" or f["code"] == FILTER[topic]
    ]
    if not candidates:
        message = "No matching signal in eligible groups."
        if topic == "locks" and any(
            g["current"]["lock_samples"] is None for g in report["ranking"]
        ):
            return {"source": "insufficient", "message": "Lock attribution incomplete."}
        return {"source": "rules", "message": message}
    hit = max(
        candidates,
        key=lambda f: (f["change_ms_per_s"], f["code"] == "possible_lock_contention"),
    )
    a, b = hit["baseline"], hit["current"]
    choices = [
        f"Mean execution {a['mean_ms']:.2f} → {b['mean_ms']:.2f} ms per call.",
        f"Call rate {a['calls_per_s']:.2f} → {b['calls_per_s']:.2f} per second.",
    ]
    if hit["code"] == "possible_lock_contention":
        choices[1] = f"Lock waits observed in {b['lock_samples']} current samples."
    emphasis = rank(TOPICS[topic], choices, workspace=True)
    # Explicit topics have a known primary metric. Reject off-topic emphasis.
    preferred = int(hit["code"] in {"possible_lock_contention", "volume"})
    if topic != "investigate" and emphasis != preferred:
        emphasis = None
    if (preferred if emphasis is None else emphasis) == 1:
        choices.reverse()
    return {
        "source": "local_model" if emphasis is not None else "rules",
        "message": LABELS[hit["code"]],
        "group": hit["group"],
        "code": hit["code"],
        "observations": choices,
        "alternative": hit["alternative"],
        "next_check": hit["next_check"],
        "caveat": hit["caveat"],
        "samples": [s["id"] for s in report["evidence"]],
    }
