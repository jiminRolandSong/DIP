"""Disposable synthetic agent on a network with access to the edge only."""

import http.client
import json
import os
import ssl
import time
from uuid import uuid4

from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample

trust = ssl.create_default_context(cadata=os.environ["EDGE_CA"])


def request(path, expected, event=None):
    client = http.client.HTTPSConnection("lab.up.railway.app", context=trust, timeout=4)
    try:
        if event:
            client.request(
                "POST",
                path,
                event.model_dump_json(),
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + os.environ["TOKEN"],
                    "X-Forwarded-Proto": "http",
                    "X-Forwarded-For": "invalid",
                    "X-Test": "DIP_LOG_CANARY",
                },
            )
        else:
            client.request("GET", path)
        response = client.getresponse()
        assert response.status == expected, response.status
        return response.read()
    finally:
        client.close()


for attempt in range(15):
    try:
        if b"Database activity" in request("/", 200):
            break
    except (ConnectionRefusedError, AssertionError):
        if attempt == 14:
            raise
        time.sleep(0.3)
request("/live.json?marker=DIP_LOG_CANARY", 404)
assert json.loads(request("/live.json", 200)) == {
    "heartbeat": None,
    "agent": None,
    "points": [],
    "queries": [],
    "since": None,
    "incidents": [],
    "details": [],
    "outages": [],
    "schedule": None,
}
time.sleep(1)
now = int(time.time())
base = {
    "version": 2,
    "engine": "postgresql",
    "epoch": uuid4(),
    "sequence": time.time_ns(),
    "observed": now,
    "status": "available",
}
beat = Heartbeat(
    **base,
    event_id=uuid4(),
    poll=2,
    queued=0,
    oldest_seconds=0,
    dropped=0,
    storage_error=False,
)
sample = Sample(
    **base,
    event_id=uuid4(),
    tick=20,
    commits=12345,
    rollbacks=100,
    restart=1,
    scope="database",
    target_time=now,
    activity="available",
    active=6,
    waits=2,
)
request(HEARTBEAT, 201, beat)
request(SAMPLES, 201, sample)
request(SAMPLES, 200, sample)
view = json.loads(request("/live.json", 200))
assert (
    view["heartbeat"] < 15
    and len(view["points"]) == 1
    and view["points"][0][1:3] == [6, 2]
)
