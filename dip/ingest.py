"""Machine-only ingest. Never echo a payload or authorization header."""

import re

from anyio import to_thread
from fastapi import Request, Response
from pydantic import ValidationError

from dip.counters import Counters
from dip.portal import fingerprint
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample


async def receive(request: Request, *, relay=None) -> Response:
    if request.method != "POST":
        return Response(status_code=405)
    headers = request.headers
    auth = headers.getlist("authorization")
    if (
        len(auth) != 1
        or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth[0])
        or "cookie" in headers
        or "origin" in headers
        or request.scope["query_string"]
    ):
        return Response(status_code=401)
    if (
        headers.getlist("content-type") != ["application/json"]
        or "content-encoding" in headers
    ):
        return Response(status_code=415)
    model = {HEARTBEAT: Heartbeat, SAMPLES: Sample}.get(request.scope["path"], Counters)
    limit = 256 if model is Counters else 20480 if model is Sample else 2048
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            return Response(status_code=413)
        body.extend(chunk)
    try:
        point = model.model_validate_json(body)
    except ValidationError:
        return Response(status_code=422)
    if relay is not None:
        return Response(
            status_code=await to_thread.run_sync(
                relay, request.scope["path"], bytes(body), auth[0]
            )
        )
    status = await to_thread.run_sync(
        request.app.state.accounts.ingest
        if model is Counters
        else request.app.state.accounts.push,
        fingerprint(auth[0][7:]),
        point,
    )
    return Response(status_code=status)
