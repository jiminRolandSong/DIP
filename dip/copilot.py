"""Bounded local inference. The model ranks two verified observations."""

import json
import os
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.client import HTTPException as ProtocolError
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException, Request
from pydantic import BaseModel

from dip.collector import slot_for
from dip.history import Metric, read_page

Topic = Literal["change", "investigate"]
inference = BoundedSemaphore(1)


class Answer(BaseModel):
    source: Literal["local_model", "rules", "insufficient"]
    message: str
    samples: list[UUID]
    end: datetime


def rank(question: str, choices: list[str], *, workspace: bool = False) -> int | None:
    if os.getenv("DIP_COPILOT") != "1" or not inference.acquire(blocking=False):
        return None
    client = (
        HTTPConnection("127.0.0.1", 18080, timeout=4)
        if workspace
        else HTTPConnection("model", 8080, timeout=4)
    )
    try:
        prompt = f"<|im_start|>user\n{question} Choose the most relevant DBA observation. Reply A or B.\nA. {choices[0]}\nB. {choices[1]}<|im_end|>\n<|im_start|>assistant\n"
        payload = {
            "prompt": prompt,
            "grammar": 'root ::= "A" | "B"',
            "temperature": 0,
            "n_predict": 2,
            "cache_prompt": False,
        }
        client.request(
            "POST",
            "/completion",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status == 200:
            data = json.loads(response.read(16384))
            if isinstance(data, dict) and data.get("content") in ("A", "B"):
                return int(data["content"] == "B")
    except (OSError, ProtocolError, ValueError):
        return None
    finally:
        client.close()
        inference.release()
    return None


def explain(rows: list[Metric], end: datetime, topic: Topic) -> Answer:
    if len(rows) != 5 or any(
        r.slot_utc != end - timedelta(seconds=15 * (4 - i))
        or r.quality.get("clock_skew")
        or r.rate_reason
        or r.commits_per_s is None
        or r.rollbacks_per_s is None
        for i, r in enumerate(rows)
    ):
        return Answer(
            source="insufficient",
            message="Need five continuous valid rate samples ending at the latest completed slot.",
            samples=[],
            end=end,
        )
    choices = []
    for key, name, check in [
        ("commits_per_s", "Commits", "Compare call rates for the same interval."),
        (
            "rollbacks_per_s",
            "Rollbacks",
            "Check whether rollbacks were expected before diagnosing an error.",
        ),
    ]:
        rates = [getattr(r, key) for r in rows]
        change = f"{name} moved from {rates[0]:.3f}/s to {rates[-1]:.3f}/s over one minute. Peak {max(rates):.3f}/s."
        choices.append(change + " " + check if topic == "investigate" else change)
    question = (
        "What should I investigate first?"
        if topic == "investigate"
        else "Which rate changed more?"
    )
    index = rank(question, choices)
    if index is None:
        index = int(
            abs(rows[-1].rollbacks_per_s - rows[0].rollbacks_per_s)
            > abs(rows[-1].commits_per_s - rows[0].commits_per_s)
        )
        source = "rules"
    else:
        source = "local_model"
    return Answer(
        source=source,
        message=choices[index] + " " + choices[1 - index],
        samples=[r.sample_id for r in rows],
        end=end,
    )


def copilot(request: Request, topic: Topic) -> Answer:
    now = datetime.now(UTC)
    end = slot_for(now)
    start = end - timedelta(seconds=90)
    try:
        page = read_page(
            request.app.state.store, start, end, start, 6, request.app.state.alias
        )
    except sa.exc.SQLAlchemyError:
        raise HTTPException(503, "Repository unavailable") from None
    rows = page.items[-5:]
    if (
        rows
        and rows[-1].slot_utc >= end - timedelta(seconds=15)
        and timedelta(0) <= now - rows[-1].captured_at <= timedelta(seconds=30)
    ):
        return explain(rows, rows[-1].slot_utc, topic)
    return explain([], end, topic)
