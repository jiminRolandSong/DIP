"""Isolated PostgreSQL fault injection. Only the fixture can move stored clocks."""

import json
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import sqlalchemy as sa

from dip.agent import send
from dip.telemetry import Heartbeat, Sample
from dip.tenants import COOKIE


def exercise(engine, context, sessions, manage, read, run_once):
    token = manage("bob", "register", label="signal-lab")
    with TemporaryDirectory() as root:
        assert run_once(token, "--spool", str(Path(root) / "pending")) == 0

    def alerts():
        return json.loads(read("bob", "/api/v2/alerts"))

    state = alerts()
    (source,) = state["streams"]
    stream = state["streams"][source]
    revision = stream["revision"]
    assert not json.loads(read("alice", "/api/v2/alerts"))["streams"]
    assert b"Alert policy" in read("bob", "/")
    path = f"/api/v2/installations/{source}/metrics"
    samples = json.loads(read("bob", path))["items"]
    assert samples[0]["payload"]["commits"] > 0
    assert b"Rollbacks/s" in read("bob", f"/history/{source}")
    epoch = uuid4()

    def request(handle, action=None, **fields):
        link = HTTPSConnection("localhost", 8444, context=context, timeout=5)
        headers = {
            "Cookie": f"{COOKIE}={sessions[handle]}",
            "Origin": "https://localhost:8444",
        }
        try:
            if action:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                link.request(
                    "POST",
                    "/alerts",
                    urlencode(
                        dict(action=action, source=source, revision=revision, **fields)
                    ),
                    headers,
                )
            else:
                link.request("GET", path, headers=headers)
            return link.getresponse().status
        finally:
            link.close()

    assert request("alice") == 404
    settings = {"threshold": 60, "failures": 3, "version": 1}
    assert request("alice", "disable", **settings) == 409
    assert request("bob", "enable", **settings) == 303
    assert request("bob", "disable", **settings) == 409

    def execute(sql):
        with engine.begin() as conn:
            conn.execute(sa.text(sql), {"source": source})

    def evaluate():
        execute("SELECT tenancy.evaluate()")
        execute("SELECT tenancy.dispatch()")

    execute(
        "UPDATE tenancy.stream SET beat_at=now()-interval '90 seconds' WHERE source=:source"
    )
    evaluate()
    evaluate()
    data = alerts()
    (event,) = data["incidents"]
    assert event["rule"] == "signal" and len(data["inbox"]) == 1
    assert request("alice", "ack", incident=event["id"]) == 409
    assert request("bob", "ack", incident=event["id"]) == 303
    assert alerts()["incidents"][0]["closed"] is None

    old = Sample(
        version=2,
        engine="postgresql",
        epoch=epoch,
        event_id=uuid4(),
        sequence=1,
        observed=int(time.time()) - 240,
        tick=1.0,
        status="timeout",
    )
    assert send(old, token, context) == 201
    assert send(old, token, context) == 200
    assert send(old.model_copy(update={"tick": 2.0}), token, context) == 409
    assert len(json.loads(read("bob", path))["items"]) == 2
    evaluate()
    assert len(alerts()["inbox"]) == 1

    def pulse(status):
        time.sleep(1.05)
        beat = Heartbeat(
            version=2,
            engine="postgresql",
            epoch=epoch,
            event_id=uuid4(),
            sequence=time.time_ns(),
            observed=int(time.time()),
            poll=time.time_ns(),
            status=status,
            queued=0,
            oldest_seconds=0,
            dropped=0,
            storage_error=False,
        )
        assert send(beat, token, context) == 201
        assert send(beat, token, context) == 409
        evaluate()

    for _ in range(3):
        pulse("timeout")
    data = alerts()
    assert len(data["inbox"]) == 3
    assert data["incidents"][0]["rule"] == "observation"
    pulse("available")
    pulse("available")
    assert len(alerts()["inbox"]) == 4
    execute("""UPDATE tenancy.stream SET beat_at=now()-interval '50 seconds',
        fresh_slot=extract(epoch FROM now())::bigint-65 WHERE source=:source""")
    evaluate()
    assert len(alerts()["inbox"]) == 4
    execute("UPDATE tenancy.stream SET fresh_slot=fresh_slot-120 WHERE source=:source")
    evaluate()
    assert alerts()["incidents"][0]["rule"] == "delivery"
    assert request("bob", "disable", threshold=60, failures=3, version=2) == 303
    assert all(a["closed"] for a in alerts()["incidents"])
    assert not json.loads(read("alice", "/api/v2/alerts"))["inbox"]
    assert request("bob", "mute", threshold=60, failures=3, version=3) == 303
    before = len(alerts()["inbox"])
    evaluate()
    assert len(alerts()["inbox"]) == before
    assert request("bob", "enable", threshold=60, failures=3, version=4) == 303

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: execute("SELECT tenancy.evaluate()"), range(2)))
    execute("SELECT tenancy.dispatch()")
    evaluate()
    assert len(alerts()["inbox"]) == before + 1
    manage("bob", "rotate", installation=source, revision=revision)
    assert not alerts()["streams"] and not alerts()["incidents"]
    assert send(old, token, context) == 401
    # A local, bound but non-listening port simulates an unavailable observer DB.
    offline = manage("bob", "register", label="offline")
    with socket.socket() as sock, TemporaryDirectory() as root:
        sock.bind(("127.0.0.1", 0))
        with patch.dict(os.environ, {"TARGET_PORT": str(sock.getsockname()[1])}):
            assert run_once(offline, "--spool", root) == 1
    (other,) = alerts()["streams"].values()
    assert other["beat"]["status"] == "unavailable"
    failed = json.loads(read("bob", f"/api/v2/installations/{other['source']}/metrics"))
    assert failed["items"][0]["payload"]["commits"] is None
    assert failed["items"][0]["rate_reason"] == "unavailable"
    print(
        "Verified v2 history, backfill, owner isolation, three alert rules, acknowledgement, recovery and deduplication"
    )
