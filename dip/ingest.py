"""Machine-only ingest. Never echo a payload or authorization header."""

import re

from anyio import to_thread
from fastapi import Request, Response
from pydantic import ValidationError

from dip.counters import Counters
from dip.portal import fingerprint


async def receive(request: Request) -> Response:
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
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 256:
            return Response(status_code=413)
        body.extend(chunk)
    try:
        point = Counters.model_validate_json(body)
    except ValidationError:
        return Response(status_code=422)
    status = await to_thread.run_sync(
        request.app.state.accounts.ingest, fingerprint(auth[0][7:]), point
    )
    return Response(status_code=status)
