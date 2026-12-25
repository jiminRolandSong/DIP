"""Disposable internal-network client for the staging image."""

import http.client
import os
import ssl
import sys
import time
from uuid import uuid4

from dip.telemetry import HEARTBEAT, Heartbeat

trust = ssl.create_default_context(cadata=os.environ["DIP_RECEIVER_CERT_PEM"])
host = "dip-receiver.railway.internal"
body = Heartbeat(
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


def check(status: int, **extra: str) -> None:
    client = http.client.HTTPSConnection(host, 9443, context=trust, timeout=4)
    try:
        client.request(
            "POST", HEARTBEAT, body, {"Content-Type": "application/json", **extra}
        )
        response = client.getresponse()
        assert response.status == status, response.status
        assert not response.read()
    finally:
        client.close()


for attempt in range(20):
    try:
        check(401)
        break
    except ConnectionRefusedError:
        if attempt == 19:
            raise
        time.sleep(0.25)
check(403, **{"X-Forwarded-Proto": "https"})
check(int(sys.argv[1]), Authorization="Bearer " + os.environ["TOKEN"])
