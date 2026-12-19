"""Probe the two mounted apps on loopback. No token in shell arguments or logs."""

import json
import secrets
import sys
import time
from base64 import b64encode
from http.client import HTTPConnection
from pathlib import Path

from dip.users import issue, record

port = int(sys.argv[1])
directory = Path(".secrets/access")
name = "check_" + secrets.token_hex(8)


def read(path: str, token: str, status: int = 200) -> dict:
    client = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        auth = b64encode(f"{name}:{token}".encode()).decode()
        client.request("GET", path, headers={"Authorization": "Basic " + auth})
        response = client.getresponse()
        assert response.status == status, (path, response.status)
        return json.loads(response.read())
    finally:
        client.close()


try:
    old = issue(directory, name, ["mysql"])
    read("/api/v1/metrics", old, 403)
    token = issue(directory, name, ["primary", "mysql"])
    read("/mysql/api/v1/health", old, 401)
    sample_ids = set()
    for prefix, engine in [("/api/v1/", "postgresql"), ("/mysql/api/v1/", "mysql")]:
        health = read(prefix + "health", token)
        assert health["ready"] and health["capabilities"]["engine"] == engine
        for _ in range(22):
            points = read(prefix + "metrics", token)["items"]
            if len(points) >= 2 and points[-1]["commits_per_s"] is not None:
                break
            time.sleep(2)
        else:
            raise AssertionError("No continuous rates")
        ids = {p["sample_id"] for p in points}
        assert ids and not ids.intersection(sample_ids)
        sample_ids.update(ids)
        for resource in ("queries", "findings", "copilot?topic=change"):
            result = read(prefix + resource, token)
        print(engine, len(ids), "distinct samples, copilot", result["source"])
    plan = read("/mysql/api/v1/plan", token)
    assert plan["before"]["access"] == "ALL"
    assert (
        plan["after"]["access"] == "ref"
        and plan["after"]["rows"] < plan["before"]["rows"]
    )
finally:
    record(directory, name).unlink(missing_ok=True)
read("/api/v1/health", token, 401)
print("Revocation verified")
