"""Disposable fixtures only. Neither service receives the fixture operator login."""

import json
import os
import secrets
import ssl
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection

import sqlalchemy as sa

from dip.agent import send
from dip.config import ca_file, database
from dip.counters import Counters
from dip.portal import fingerprint
from dip.tenants import COOKIE


def check() -> None:
    context = ssl.create_default_context(cafile=ca_file())
    engine = sa.create_engine(database("migrator"), hide_parameters=True)
    tokens = {handle: secrets.token_urlsafe(32) for handle in ("alice", "bob")}
    sessions = {handle: secrets.token_urlsafe(32) for handle in tokens}
    with engine.begin() as conn:
        for handle, token in tokens.items():
            conn.execute(
                sa.text("""INSERT INTO tenancy.installation(organization_id,token_hash)
                    SELECT organization_id,:digest FROM tenancy.account WHERE handle=:handle"""),
                {"handle": handle, "digest": fingerprint(token)},
            )
            conn.execute(
                sa.text(
                    "SELECT tenancy.issue(id,:digest) FROM tenancy.account WHERE handle=:handle"
                ),
                {"handle": handle, "digest": fingerprint(sessions[handle])},
            )

    def read(handle: str, path: str = "/api/v1/installations/latest") -> bytes:
        link = HTTPSConnection("localhost", 8444, context=context, timeout=5)
        try:
            link.request(
                "GET", path, headers={"Cookie": f"{COOKIE}={sessions[handle]}"}
            )
            response = link.getresponse()
            assert response.status == 200
            return response.read()
        finally:
            link.close()

    agent_env = {
        k: os.environ[k]
        for k in (
            "DIP_CLOUD",
            "TARGET_HOST",
            "TARGET_PORT",
            "OBSERVER_PASSWORD",
            "DIP_CA_PEM",
        )
    }
    agent_env["DIP_AGENT_TOKEN"] = tokens["alice"]
    subprocess.run(
        [sys.executable, "-m", "dip.agent", "--once"],
        env=agent_env,
        check=True,
        timeout=25,
    )
    (alice,) = json.loads(read("alice"))
    assert alice["commits"] > 0
    assert b"Transaction totals" in read("alice", "/")
    assert json.loads(read("bob")) == []
    replay = Counters(**{k: alice[k] for k in Counters.model_fields})
    assert send(replay, tokens["alice"], context) == 409
    assert send(replay, secrets.token_urlsafe(32), context) == 401
    slot = int(time.time()) // 15 * 15
    stale = Counters(slot=slot - 120, commits=1, rollbacks=2)
    assert send(stale, tokens["bob"], context) == 422
    point = Counters(slot=slot, commits=723, rollbacks=12)
    with ThreadPoolExecutor(2) as pool:
        statuses = list(
            pool.map(lambda _: send(point, tokens["bob"], context), range(2))
        )
    assert sorted(statuses) == [201, 409]
    older = Counters(slot=slot - 15, commits=0, rollbacks=0)
    assert send(older, tokens["bob"], context) == 409
    assert (
        send(Counters(slot=slot + 120, commits=1, rollbacks=0), tokens["bob"], context)
        == 422
    )
    (bob,) = json.loads(read("bob"))
    assert bob["commits"] == 723 and bob["installation_id"] != alice["installation_id"]
    assert json.loads(
        read("alice", "/api/v1/installations/latest?organization_id=other")
    ) == [alice]
    with engine.begin() as conn:
        assert conn.scalar(sa.text("SELECT count(*) FROM tenancy.counter_sample")) == 2
        conn.execute(
            sa.text(
                "UPDATE tenancy.installation SET revoked_at=now() WHERE token_hash=:digest"
            ),
            {"digest": fingerprint(tokens["bob"])},
        )
    assert send(point, tokens["bob"], context) == 401
    assert json.loads(read("bob")) == []
    engine.dispose()
    print(
        "Verified observer agent, TLS, scoped counters, concurrent replay and revocation"
    )


if __name__ == "__main__":
    check()
