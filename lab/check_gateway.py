"""Offline fixture checks from the agent uplink. No token or target access."""

import socket
import ssl
import sys
import time
from http.client import HTTPSConnection

from dip.telemetry import HEARTBEAT, SAMPLES

context = ssl.create_default_context(cafile="/edge.crt")


def request(path=HEARTBEAT, method="POST", body=b"{}", **headers):
    connection = HTTPSConnection("ingest.test", 9443, timeout=3, context=context)
    try:
        connection.request(
            method, path, body, {"Content-Type": "application/json", **headers}
        )
        return connection.getresponse().status
    finally:
        connection.close()


for host in ("receiver.test", "store.test", "target.test"):
    try:
        socket.getaddrinfo(host, None)
    except socket.gaierror:
        continue
    raise RuntimeError("Unexpected private name visible on agent uplink")

for attempt in range(15):
    try:
        if request() == (502 if sys.argv[1] == "untrusted" else 401):
            break
    except ConnectionError:
        pass
    time.sleep(0.5)
else:
    raise RuntimeError("Gateway not ready")

if sys.argv[1] == "untrusted":
    if request() != 502:
        raise RuntimeError("Expected rejection of unrelated upstream trust")
    sys.exit(0)

cases = [
    (404, {"path": "/docs"}),
    (401, {"path": SAMPLES}),
    (401, {"Forwarded": "proto=https", "X-Forwarded-Host": "other.test"}),
    (403, {"Host": "other.test"}),
    (403, {"Origin": "https://other.test"}),
    (403, {"Cookie": "session=invalid"}),
    (404, {"path": "/api/v1/agent/counters"}),
    (404, {"path": SAMPLES + "?unexpected=1"}),
    (405, {"method": "GET"}),
    (413, {"body": bytes(2049)}),
    (413, {"path": SAMPLES, "body": bytes(20481)}),
    (415, {"Content-Encoding": "gzip"}),
]
for number, (expected, args) in enumerate(cases):
    status = request(**args)
    if status != expected:
        raise RuntimeError(f"Gateway check {number}: expected {expected}, got {status}")
