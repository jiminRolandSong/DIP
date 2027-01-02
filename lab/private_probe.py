"""Edge stand-in for the private lab. Runs inside the isolated Docker network."""

import http.client
import json
import os
import re
import secrets
import ssl
import time
from urllib.parse import urlencode
from uuid import uuid4

from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat

given = json.loads(os.environ["INPUT"])
PUBLIC = "app.dipcloud.dev"
WEB = ("dip-workspace.railway.internal", 8443)
API = ("dip-receiver.railway.internal", 9443)
EDGE = {"Host": PUBLIC, "X-Forwarded-Proto": "https"}


def call(peer, ca, method, path, body=None, headers=EDGE):
    client = http.client.HTTPSConnection(
        *peer, context=ssl.create_default_context(cadata=ca), timeout=15
    )
    try:
        client.request(method, path, body, headers)
        response = client.getresponse()
        return response.status, response.headers, response.read().decode()
    finally:
        client.close()


def web(method, path, body=None, **headers):
    extra = {k.replace("_", "-"): v for k, v in headers.items()}
    return call(WEB, given["workspace_ca"], method, path, body, EDGE | extra)


def form(path, cookie="", **values):
    return web(
        "POST",
        path,
        urlencode(values),
        Origin="https://" + PUBLIC,
        Content_Type="application/x-www-form-urlencoded",
        Cookie=cookie,
    )


def heartbeat():
    return Heartbeat(
        version=2,
        engine="postgresql",
        event_id=uuid4(),
        epoch=uuid4(),
        sequence=time.time_ns(),
        observed=int(time.time()),
        poll=1,
        status="available",
        queued=0,
        oldest_seconds=0,
        dropped=0,
        storage_error=False,
    ).model_dump_json()


def push(token):
    return web(
        "POST",
        HEARTBEAT,
        heartbeat(),
        Authorization="Bearer " + token,
        Content_Type="application/json",
    )[0]


def signup(code):
    password = secrets.token_urlsafe(24)
    handle = "user_" + secrets.token_hex(4)
    status, headers, _ = form(
        "/signup", handle=handle, password=password, invitation=code
    )
    return status, headers.get("set-cookie", ""), handle, password


def ready(peer, ca, path):
    for _ in range(80):
        try:
            return call(peer, ca, "GET", path)
        except ConnectionRefusedError:
            time.sleep(0.25)
    raise AssertionError("Service did not start")


def closed():
    ready(API, given["receiver_ca"], "/")
    ready(WEB, given["workspace_ca"], "/")
    # Neither listener is trusted through the other CA.
    for peer, ca in ((WEB, given["receiver_ca"]), (API, given["workspace_ca"])):
        try:
            call(peer, ca, "GET", "/")
        except ssl.SSLCertVerificationError:
            pass
        else:
            raise AssertionError("Wrong CA accepted")
    private = {"Host": f"{API[0]}:{API[1]}", "Content-Type": "application/json"}
    ca = given["receiver_ca"]
    assert call(API, ca, "POST", HEARTBEAT, heartbeat(), private)[0] == 401
    forged = private | {"Authorization": "Bearer " + "x" * 43}
    assert call(API, ca, "POST", HEARTBEAT, heartbeat(), forged)[0] == 401
    assert call(API, ca, "POST", HEARTBEAT, heartbeat(), EDGE)[0] == 403
    for bad in (
        {"Host": PUBLIC},
        EDGE | {"Host": "dipcloud.dev"},
        EDGE | {"Host": WEB[0]},
        EDGE | {"X-Forwarded-Proto": "http"},
        EDGE | {"X-Forwarded-Host": PUBLIC},
    ):
        assert call(WEB, given["workspace_ca"], "GET", "/", headers=bad)[0] == 403
    status, headers, body = web("GET", "/")
    assert status == 200 and "Invitation only" in body
    assert "no-store" in headers["cache-control"]
    for path in ("/live", "/download", "/api/v1/me"):
        assert web("GET", path)[0] == 401
    assert web("POST", SAMPLES)[0] == 401
    assert web("POST", "/login", Origin="https://dipcloud.dev")[0] == 403
    assert signup(secrets.token_urlsafe(32))[0] != 303
    return {}


def owner():
    assert signup(given["stale"])[0] != 303
    status, raw, handle, password = signup(given["code"])
    assert status == 303
    for flag in ("Secure", "HttpOnly", "SameSite=strict"):
        assert flag.lower() in raw.lower()
    assert signup(given["code"])[0] != 303
    cookie = raw.split(";")[0]
    assert form("/logout", cookie)[0] == 303
    assert web("GET", "/live", Cookie=cookie)[0] == 401
    assert form("/login", handle=handle, password="wrong" * 4)[0] != 303
    status, headers, _ = form("/login", handle=handle, password=password)
    assert status == 303
    cookie = headers["set-cookie"].split(";")[0]
    status, _, body = form(
        "/installations", cookie, action="register", label="private-lab"
    )
    assert status == 200
    token = re.search(r'value="([\w-]{43})"', body)[1]
    assert push(token) < 300  # Through the Workspace to the private receiver.
    page = web("GET", "/", Cookie=cookie)[2]
    assert "private-lab" in page and token not in page
    source = re.search(r'name="installation" value="([a-f0-9-]{36})"', page)[1]
    revision = re.search(r'name="revision" value="([a-f0-9-]{36})"', page)[1]
    return {
        "cookie": cookie,
        "token": token,
        "source": source,
        "revision": revision,
        "password": password,
    }


def tenant():
    status, raw, _, _ = signup(given["code"])
    assert status == 303
    cookie = raw.split(";")[0]
    assert "private-lab" not in web("GET", "/live", Cookie=cookie)[2]
    for path in ("connection", "history", "weekly", "sessions", "health"):
        assert web("GET", f"/{path}/{given['source']}", Cookie=cookie)[0] == 404
    return {}


def revoke():
    values = {"installation": given["source"], "revision": given["revision"]}
    result = form("/installations", given["cookie"], action="revoke", **values)
    assert result[0] < 400, result[0]
    assert push(given["token"]) == 401
    return {}


print(
    json.dumps(
        {f.__name__: f for f in (closed, owner, tenant, revoke)}[given["stage"]]()
    )
)
