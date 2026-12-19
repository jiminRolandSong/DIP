"""Offline administration of random local access tokens. No network admin API."""

import argparse
import hashlib
import hmac
import json
import re
import secrets
from base64 import b64decode
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

ACCESS = Path("/run/dip-access")
TARGETS = ("primary", "mysql")


def record(directory: Path, name: str) -> Path:
    if not re.fullmatch("[a-z][a-z0-9_-]{0,31}", name):
        raise ValueError("Invalid account name")
    return directory / (name + ".json")


def issue(directory: Path, name: str, targets: list[str]) -> str:
    path = record(directory, name)
    if not targets or not set(targets) <= set(TARGETS):
        raise ValueError("Unknown target")
    token = secrets.token_urlsafe(32)
    with NamedTemporaryFile(mode="w", dir=directory, delete=False) as tmp:
        json.dump(
            {
                "digest": hashlib.sha256(token.encode()).hexdigest(),
                "targets": sorted(set(targets)),
            },
            tmp,
        )
    Path(tmp.name).replace(path)
    return token


def authenticate(header: str) -> list[str]:
    try:
        scheme, encoded = header.split(" ", 1)
        if scheme.lower() != "basic" or len(encoded) > 128:
            return []
        name, token = b64decode(encoded, validate=True).decode("ascii").split(":", 1)
        if not re.fullmatch("[A-Za-z0-9_-]{43}", token):
            return []
        entry = json.loads(record(ACCESS, name).read_text())
        targets = entry["targets"]
        if (
            isinstance(targets, list)
            and set(targets) <= set(TARGETS)
            and hmac.compare_digest(
                entry["digest"], hashlib.sha256(token.encode()).hexdigest()
            )
        ):
            return targets
    except (KeyError, OSError, TypeError, ValueError):
        pass
    return []


class Access(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.scope["path"] in ("/api/v1/live", "/style.css", "/dashboard.js"):
            return await call_next(request)
        targets = authenticate(request.headers.get("authorization", ""))
        headers = {"Cache-Control": "no-store"}
        if not targets:
            headers["WWW-Authenticate"] = 'Basic realm="DIP local"'
            return JSONResponse({"code": "authentication_required"}, 401, headers)
        if request.app.state.alias not in targets:
            return JSONResponse({"code": "target_denied"}, 403, headers)
        request.state.targets = targets
        response = await call_next(request)
        response.headers.update(headers)
        return response


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    add = actions.add_parser(
        "issue", help="Create or replace an account and rotate its token"
    )
    add.add_argument("name")
    add.add_argument("targets", nargs="+", choices=TARGETS)
    actions.add_parser("revoke").add_argument("name")
    actions.add_parser("list")
    args = cli.parse_args()
    directory = Path(".secrets/access")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == "list":
        for file in sorted(directory.glob("*.json")):
            print(file.stem, *json.loads(file.read_text())["targets"])
    elif args.action == "revoke":
        record(directory, args.name).unlink(missing_ok=True)
    else:
        print(issue(directory, args.name, args.targets))


if __name__ == "__main__":
    main()
