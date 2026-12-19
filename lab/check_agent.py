"""Disposable fixtures only. Neither service receives the fixture operator login."""

import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection
from urllib.parse import urlencode

import sqlalchemy as sa

from dip.agent import send
from dip.config import ca_file, database
from dip.counters import Counters
from dip.portal import fingerprint
from dip.tenants import COOKIE


def agent_env(token: str) -> dict[str, str]:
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
    agent_env["DIP_AGENT_TOKEN"] = token
    return agent_env


def run_once(token: str, *args: str) -> int:
    return subprocess.run(
        [sys.executable, "-m", "dip.agent", "--once", *args],
        env=agent_env(token),
        check=False,
        timeout=25,
    ).returncode


def check() -> None:
    context = ssl.create_default_context(cafile=ca_file())
    engine = sa.create_engine(database("migrator"), hide_parameters=True)
    sessions = {handle: secrets.token_urlsafe(32) for handle in ("alice", "bob")}
    with engine.begin() as conn:
        for handle, session in sessions.items():
            conn.execute(
                sa.text(
                    "SELECT tenancy.issue(id,:digest) FROM tenancy.account WHERE handle=:handle"
                ),
                {"handle": handle, "digest": fingerprint(session)},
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

    def manage(handle: str, action: str, expected: int = 200, **fields: str) -> str:
        link = HTTPSConnection("localhost", 8444, context=context, timeout=5)
        try:
            link.request(
                "POST",
                "/installations",
                urlencode({"action": action, **fields}),
                {
                    "Cookie": f"{COOKIE}={sessions[handle]}",
                    "Origin": "https://localhost:8444",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            response = link.getresponse()
            assert response.status == expected
            assert "no-store" in response.headers["cache-control"]
            body = response.read()
            if expected != 200:
                assert b"Installation token" not in body
                return ""
            match = re.search(rb'value="([A-Za-z0-9_-]{43})"', body)
            assert match
            return match[1].decode()
        finally:
            link.close()

    def controls(handle: str) -> dict[str, str]:
        body = read(handle, "/")
        return dict(
            re.findall(
                r'name="(installation|revision)" value="([0-9a-f-]+)"', body.decode()
            )
        )

    tokens = {h: manage(h, "register", label="orders-lab") for h in sessions}
    manage("bob", "register", 409, label="ORDERS-LAB")
    bob_form = controls("bob")
    manage("alice", "revoke", 409, **bob_form)
    manage("alice", "rotate", 409, **bob_form)
    old = tokens["bob"]
    tokens["bob"] = manage("bob", "rotate", **bob_form)
    manage("bob", "rotate", 409, **bob_form)
    assert send(Counters(slot=0, commits=0, rollbacks=0), old, context) == 401
    assert b"Waiting for agent" in read("alice", "/")

    assert run_once(tokens["alice"]) == 0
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
        assert (
            conn.scalar(
                sa.text(
                    "SELECT count(*) FROM tenancy.counter_sample c JOIN tenancy.installation i ON i.id=c.installation_id WHERE i.revoked_at IS NULL"
                )
            )
            == 2
        )
    current = controls("bob")
    manage("bob", "revoke", 303, **current)
    manage("bob", "rotate", 409, **current)
    assert b"No databases connected" in read("bob", "/")
    new = manage("alice", "rotate", **controls("alice"))
    assert b"Waiting for agent" in read("alice", "/")
    assert send(replay, tokens["alice"], context) == 401
    assert send(replay, new, context) == 409
    assert json.loads(read("alice")) == []
    assert send(point, tokens["bob"], context) == 401
    assert json.loads(read("bob")) == []
    from lab.check_alerts import exercise

    exercise(engine, context, sessions, manage, read, run_once)
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    token = manage("alice", "register", label="mysql-agent")
    with (
        TemporaryDirectory() as root,
        patch.dict(
            os.environ,
            {
                "TARGET_PORT": os.environ["LAB_MYSQL_PORT"],
                "OBSERVER_PASSWORD": Path(os.environ["LAB_MYSQL_SECRET"])
                .read_text()
                .strip(),
            },
        ),
    ):
        assert (
            run_once(token, "--engine", "mysql", "--spool", str(Path(root) / "pending"))
            == 0
        )
    streams = json.loads(read("alice", "/api/v2/alerts"))["streams"]
    (source,) = streams
    assert streams[source]["beat"]["engine"] == "mysql"
    point = json.loads(read("alice", f"/api/v2/installations/{source}/metrics"))[
        "items"
    ][0]["payload"]
    assert point["scope"] == "server" and point["activity"] == "unsupported"
    assert point["queries"]["status"] == "available"
    assert send(replay, token, context) == 409
    if os.getenv("DIP_REMOTE_TEST") == "1":
        for site, handle in (("a", "alice"), ("b", "bob")):
            folder = Path(os.environ["DIP_FIXTURE_ROOT"]) / site
            folder.mkdir(mode=0o700)
            (folder / "token").write_text(
                manage(handle, "register", label="remote-" + site)
            )
    engine.dispose()
    print(
        "Verified observer agent, TLS, scoped counters, concurrent replay and revocation"
    )


if __name__ == "__main__":
    check()
