"""Local TLS rehearsal using the managed role fixture and a separate PC shop."""

import hashlib
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import httpx2
import sqlalchemy as sa
import uvicorn

from deploy.supabase import migrate
from dip import onboard, receiver
from dip.adapters.personal import HostedAccounts
from dip.adapters.postgres import Postgres
from dip.agent import run_v2
from dip.counters import PATH
from dip.telemetry import SAMPLES
from dip.tenants import workspace_app
from installer import desktop, setup_agent
from lab import desktop_https

root = Path(sys.argv[1])
shop = root / "pc"
origin = "https://localhost:8445"
private = "dip-receiver.railway.internal"


def url(role):
    return sa.URL.create(
        "postgresql+psycopg",
        username=role,
        password=(root / role).read_text(),
        host="localhost",
        port=int(sys.argv[2]),
        database="postgres",
        query={"sslmode": "verify-full", "sslrootcert": str(root / "server.crt")},
    )


def provision():
    engine = sa.create_engine(url("migrator"), hide_parameters=True)
    with engine.begin() as conn:
        assert migrate(conn, True) == "Applied t007"
    engine.dispose()
    code = secrets.token_urlsafe(32)
    with open("deploy/personal.sql") as sql:
        subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                sys.argv[3],
                "psql",
                "-XqAt",
                "-U",
                "migrator",
                "-d",
                "postgres",
                "-v",
                "managed_workspace=1",
                "-v",
                "bootstrap=" + hashlib.sha256(code.encode()).hexdigest(),
            ],
            stdin=sql,
            check=True,
        )
    return code


@contextmanager
def serve(app, port, cert, key):
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            proxy_headers=False,
            ws="none",
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
        )
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            assert thread.is_alive()
            time.sleep(0.1)
        assert server.started
        yield
    finally:
        server.should_exit = True
        thread.join(10)


@contextmanager
def contention():
    """Two synthetic clients share the observer identity solely in this lab."""
    probe = Postgres(
        sa.URL.create(
            "postgresql+psycopg",
            username="observer",
            password=(shop / "password").read_text(),
            host="localhost",
            port=55433,
            database="shop",
            query={
                "sslmode": "verify-full",
                "sslrootcert": str(shop / "shop/server.crt"),
            },
        )
    )
    caps = probe.probe()
    probe.sessions_enabled = True
    assert probe.collect(time.monotonic() + 5, caps).sessions == "restricted"
    with (
        probe.connect() as holder,
        probe.connect() as waiter,
        ThreadPoolExecutor(1) as pool,
    ):
        holder.execute("SELECT pg_advisory_xact_lock(27001)")
        waiter.execute("SET LOCAL statement_timeout='25s'")
        future = pool.submit(
            waiter.execute, "SELECT pg_advisory_xact_lock(27001) /* hidden_marker */"
        )
        try:
            for _ in range(40):
                sample = probe.collect(time.monotonic() + 5, caps)
                if getattr(sample.sessions, "links", ()):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("Expected a visible lock pair")
            assert sample.sessions.visibility == "visible"
            assert sample.sessions.idle_tx == 1 and sample.sessions.running == 1
            assert sample.sessions.links[0].idle_transaction
            assert sample.sessions.links[0].wait_ms is not None
            assert "hidden_marker" not in sample.sessions.model_dump_json()
            with probe.connect() as conn:
                durations = []
                for _ in range(20):
                    start = time.monotonic()
                    result = probe._sessions(
                        conn,
                        int(caps.source_id.split(":")[-1]),
                        start + 2,
                        caps.activity,
                        probe._access(conn),
                    )
                    durations.append((time.monotonic() - start) * 1000)
                    assert result.links and not result.partial
                print(
                    f"Session probe (20 warm-connection samples) p95 {sorted(durations)[18]:.2f} ms, max {max(durations):.2f} ms"
                )
            yield
        finally:
            holder.rollback()
            future.result(timeout=5)
            waiter.rollback()
    assert probe.collect(time.monotonic() + 5, caps).sessions == "restricted"


def second_owner(context, foreign, detail):
    """Use the standalone agent against a second isolated synthetic tenant."""
    invite = secrets.token_urlsafe(32)
    with sa.create_engine(url("migrator")).begin() as conn:
        conn.execute(
            sa.text("INSERT INTO tenancy.invitation(digest) VALUES (:digest)"),
            {"digest": hashlib.sha256(invite.encode()).hexdigest()},
        )
    with httpx2.Client(
        base_url=origin, verify=context, trust_env=False, headers={"Origin": origin}
    ) as other:
        password = secrets.token_urlsafe()
        auth = {"handle": "another", "password": password}
        assert (
            other.post("/signup", data={**auth, "invitation": invite}).status_code
            == 303
        )
        assert other.post("/logout").status_code == 303
        assert other.get("/live").status_code == 401
        assert other.post("/login", data=auth).status_code == 303
        assert "private-shop" not in other.get("/live").text
        for path in (f"/connection/{foreign}", f"/weekly/{foreign}", detail):
            assert other.get(path).status_code == 404
        response = other.post(
            "/installations", data={"action": "register", "label": "second-lab"}
        )
        assert "./dip-cloud connect " + origin in response.text
        token = re.search(r'value="([\w-]{43})"', response.text)[1]
        answers = iter(
            [
                "localhost:8445",
                "55433",
                "shop",
                str(shop / "shop/server.crt"),
                "CHECK",
                "SEND",
            ]
        )
        # Only substitute the public DNS policy and OS trust bundle in this loopback fixture.
        with (
            patch.dict(os.environ, HOME=str(root)),
            patch("dip.origin.public_host", return_value="localhost:8445"),
            patch.object(onboard, "SYSTEM_CA", root / "server.crt"),
            patch.object(
                onboard,
                "hidden",
                side_effect=[(shop / "password").read_text().strip(), token],
            ),
            patch("builtins.input", side_effect=lambda _: next(answers)),
        ):
            assert onboard.cloud_main(["connect", origin, "lab1"]) == 0
            subprocess.run(["./dip-cloud", "verify", "lab1"], check=True)
            window = other.post(
                "/installations", data={"action": "register", "label": "window"}
            )
            window_token = re.search(r'value="([\w-]{43})"', window.text)[1]
            inputs = [
                "window",
                "55433",
                "shop",
                str(shop / "shop/server.crt"),
                (shop / "password").read_text(),
                window_token,
            ]
            with patch.object(
                setup_agent, "public_host", return_value="localhost:8445"
            ):
                assert setup_agent.connect("localhost:8445", inputs) == 0
                assert setup_agent.connect("localhost:8445", inputs) == 4
            extra = other.post(
                "/installations", data={"action": "register", "label": "desktop"}
            )
            inputs[-1] = re.search(r'value="([\w-]{43})"', extra.text)[1]

            def loopback(
                adapter, token, _context, path, once, engine, *, endpoint, shutdown
            ):
                assert endpoint == ("workspace.example.org", 443)
                return run_v2(
                    adapter,
                    token,
                    context,
                    path,
                    once,
                    engine,
                    endpoint=("localhost", 8445),
                    shutdown=shutdown,
                )

            with patch.object(desktop, "run_v2", side_effect=loopback) as deliver:
                fields = ["WSL", "postgresql", *inputs]
                assert desktop.desktop("workspace.example.org", ["test", *fields]) == 0
                assert not deliver.called
                assert (
                    desktop.desktop("workspace.example.org", ["connect", *fields]) == 0
                )
                assert deliver.call_count == 1
        live = other.get("/live")
        assert live.text.count("Sample verified") == 3 and "second-lab" in live.text
        assert "private-shop" not in live.text and token not in live.text


def check(code):
    context = ssl.create_default_context(cafile=root / "server.crt")
    with httpx2.Client(
        base_url=origin,
        verify=context,
        trust_env=False,
        headers={"Origin": origin, "X-Forwarded-Proto": "https"},
    ) as client:
        assert "Invitation only" in client.get("/").text
        assert "Sign in" in client.get("/login").text
        assert "single-use code determines" in client.get("/signup").text
        assert client.get("/download").status_code == 401
        assert client.get("/", headers={"Host": "invalid"}).status_code == 403
        assert client.get("/", headers={"X-Forwarded-Proto": "http"}).status_code == 403
        assert (
            client.post(
                "/signup", headers={"Origin": "https://foreign.invalid"}
            ).status_code
            == 403
        )
        assert client.post(PATH).status_code == 404
        assert client.get("/api/v1/me").status_code == 401
        assert (
            client.post(
                "/signup",
                data={
                    "handle": "owner",
                    "password": secrets.token_urlsafe(),
                    "invitation": code,
                },
            ).status_code
            == 303
        )
        assert "Check installer availability" in client.get("/").text
        assert "Signed download unavailable" in client.get("/download").text
        blocked = client.post(
            "/installations",
            data={"action": "windows", "label": "private-shop", "release": "0" * 64},
        )
        assert blocked.status_code == 409 and "No token issued" in blocked.text
        invite = client.post("/team", data={"action": "invite"})
        assert origin + "/signup" in invite.text
        invitation = re.search(r'value="([\w-]{43})"', invite.text)[1]
        token_page = client.post(
            "/installations", data={"action": "register", "label": "private-shop"}
        )
        assert "./dip-shop connect " + origin in token_page.text
        token = re.search(r'value="([\w-]{43})"', token_page.text)[1]
        assert (
            client.post(
                SAMPLES, headers={"Authorization": "Bearer " + token}
            ).status_code
            == 401
        )
        assert "Waiting for agent" in client.get("/").text
        subprocess.run(["./dip-shop", "order"], check=True)
        with contention():
            subprocess.run(
                ["./dip-shop", "connect", origin],
                input=token + "\n",
                text=True,
                check=True,
            )
        page = client.get("/").text
        assert "Fresh &amp; verified" in page and "Download Agent" in page
        assert "Agent · " in page
        assert "Recent" in page and token not in page
        source = re.search(r'name="installation" value="([a-f0-9-]{36})"', page)[1]
        revision = re.search(r'name="revision" value="([a-f0-9-]{36})"', page)[1]
        assert (
            len(client.get(f"/api/v2/installations/{source}/metrics").json()["items"])
            == 1
        )
        receipt = client.get(f"/connection/{source}")
        assert receipt.status_code == 200 and "./dip-shop verify" in receipt.text
        assert "./dip-workspace" not in receipt.text and token not in receipt.text
        session_path = f"/api/v2/installations/{source}/sessions"
        item = client.get(session_path).json()["items"][-1]
        assert item["quality"] == "visible" and item["max_direct_waiters"] == 1
        assert item["links"][0]["idle_transaction"]
        assert "Sessions &amp; locks" in page
        health_path = f"/api/v2/installations/{source}/health"
        first = client.get(health_path).json()["items"][-1]
        assert first["connections"] >= 1 and first["max_connections"] > 0
        assert first["size_bytes"] > 0 and first["uptime_seconds"] is not None
        assert first["tps"] is None and first["quality"] == "baseline"
        assert "Database health" in page
        # Attach a synthetic closed incident to the sampled real lab lock.
        with sa.create_engine(url("migrator")).begin() as conn:
            ticket = conn.scalar(
                sa.text("""INSERT INTO tenancy.incident
                (source,revision,rule,version,evidence,closed,outcome)
                SELECT source,revision,'delivery',1,'{"reason":"available","failures": 0}',now(),'recovered'
                FROM tenancy.stream WHERE source=:source RETURNING id"""),
                {"source": source},
            )
        detail = f"/incidents/{ticket}?focus=closure"
        assert "Idle in transaction" in client.get(detail).text
        second_owner(context, source, detail)
        live = client.get("/live")
        assert (
            live.headers["refresh"] == "15"
            and "no-store" in live.headers["cache-control"]
        )
        assert "private-shop" in live.text and "second-lab" not in live.text
        assert client.get("/live?tenant=other").status_code == 400
        with httpx2.Client(
            base_url=origin, verify=context, trust_env=False, headers={"Origin": origin}
        ) as viewer:
            assert (
                viewer.post(
                    "/signup",
                    data={
                        "handle": "viewer",
                        "password": secrets.token_urlsafe(),
                        "invitation": invitation,
                    },
                ).status_code
                == 303
            )
            assert "private-shop" in viewer.get("/").text
            assert "Download Agent" not in viewer.get("/").text
            assert viewer.get("/download").status_code == 403
            view = viewer.get("/live")
            assert "private-shop" in view.text and "Manage token" not in view.text
            assert viewer.get(f"/connection/{source}").status_code == 403
            assert "Idle in transaction" in viewer.get(detail).text
            assert "Weekly report" in viewer.get(f"/weekly/{source}").text
            assert (
                viewer.post(
                    "/installations", data={"action": "register", "label": "blocked"}
                ).status_code
                == 403
            )
            assert viewer.get(f"/history/{source}").status_code == 200
            assert "Idle in transaction" in viewer.get(f"/sessions/{source}").text
            assert "PostgreSQL health" in viewer.get(f"/health/{source}").text
            assert (
                client.post(
                    "/team", data={"action": "disable", "value": "viewer"}
                ).status_code
                == 303
            )
            assert viewer.get(f"/history/{source}").status_code == 401
            assert viewer.get("/live").status_code == 401
            assert viewer.get(health_path).status_code == 401
            assert viewer.get(session_path).status_code == 401
            assert viewer.get(detail).status_code == 401
        assert (
            client.post(
                "/installations",
                data={"action": "revoke", "installation": source, "revision": revision},
            ).status_code
            == 303
        )
        result = subprocess.run(
            ["./dip-agent", "run", str(shop / "agent-default"), "--once"],
            check=False,
            capture_output=True,
        )
        assert result.returncode and b"delivery status 401" in result.stdout
        assert client.get(detail).status_code == 404
        assert client.get(f"/weekly/{source}").status_code == 404
        assert client.post("/logout").status_code == 303
        assert client.get(f"/history/{source}").status_code == 401


def main():
    code = provision()
    cert, key = root / "receiver.crt", root / "receiver.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-new",
            "-x509",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=" + private,
            "-addext",
            "subjectAltName=DNS:" + private,
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        stderr=subprocess.DEVNULL,
        check=True,
    )
    trust = ssl.create_default_context(cafile=cert)
    mode = sys.argv[4] if len(sys.argv) == 5 else "workspace"
    gui = mode in ("desktop-ci", "desktop-gui")
    authority = desktop_https.HOST if gui else "localhost:8445"
    pair = (
        desktop_https.certificate(root)
        if gui
        else (root / "server.crt", root / "server.key")
    )
    web = workspace_app(invited=True, host=authority, url=url("workspace"), trust=trust)
    if mode == "desktop-ci":
        # Inert bytes for the owner download flow. Never serve these in GUI mode.
        fixture = b"synthetic desktop fixture"
        web.state.installer = hashlib.sha256(fixture).hexdigest(), fixture
    resolve = socket.getaddrinfo

    def local(host, *args, **kwargs):
        return resolve("127.0.0.1" if host == private else host, *args, **kwargs)

    async def tunnel(scope, receive, send):
        if scope["type"] == "http" and not any(
            k == b"x-forwarded-proto" for k, v in scope["headers"]
        ):
            scope["headers"].append((b"x-forwarded-proto", b"https"))
        await web(scope, receive, send)

    os.environ["DIP_SHOP_HOME"] = str(shop)
    try:
        subprocess.run(["./dip-shop", "start"], check=True)
        assert not (shop / "store").exists() and not (shop / "web").exists()
        (shop / "rehearsal.crt").write_bytes((root / "server.crt").read_bytes())
        with (
            patch.dict(
                os.environ,
                DIP_CLOUD="1",
                DIP_STORE_PROFILE="supabase-direct",
                DIP_RECEIVER_ORIGIN="https://" + private + ":9443",
            ),
            patch.object(receiver, "database", side_effect=url),
            patch.object(socket, "getaddrinfo", local),
            serve(receiver.create_app(), 9443, cert, key),
            serve(tunnel, 443 if mode == "desktop-gui" else 8445, *pair),
        ):
            if mode == "desktop-ci":
                return desktop_https.exercise(root, code)
            if mode == "desktop-gui":
                return desktop_https.interactive(root, code)
            check(code)
        with sa.create_engine(url("migrator")).begin() as conn:
            overhead = conn.exec_driver_sql("""
                SELECT pg_column_size(payload || '{}'::jsonb)-pg_column_size(payload-'sessions'),
                    pg_column_size((payload-'sessions')||'{"sessions":"restricted"}'::jsonb)-pg_column_size(payload-'sessions')
                FROM tenancy.observation WHERE jsonb_typeof(payload->'sessions')='object'
            """).one()
            print(
                f"Session JSONB bytes one edge={overhead[0]} restricted={overhead[1]}"
            )
            legacy, regular, full = conn.exec_driver_sql("""
                SELECT pg_column_size(payload - 'health'),
                    pg_column_size(payload #- '{health,size_bytes}'),
                    pg_column_size(payload || '{}'::jsonb)
                FROM (SELECT payload-'sessions' AS payload FROM tenancy.observation WHERE jsonb_typeof(payload->'sessions')='object') base
            """).one()
            assert legacy < regular < full
            print(f"JSONB bytes legacy={legacy} health={regular} with_size={full}")
            # These counters roll over separately for each tenant and channel
            # at UTC minute boundaries. Observations are the durable delivery count.
            assert (
                conn.exec_driver_sql(
                    "SELECT count(*) FROM tenancy.observation"
                ).scalar_one()
                == 4
            )
            budgets = conn.exec_driver_sql("""
                SELECT heartbeat, array_agg(used ORDER BY used)
                FROM tenancy.ingress_budget GROUP BY heartbeat
            """).all()
            assert len(budgets) == 2
            for _, counts in budgets:
                assert len(counts) == 2 and counts[0] == 1 and 1 <= counts[1] <= 3
            conn.exec_driver_sql(
                "GRANT EXECUTE ON FUNCTION tenancy.push(text,boolean,jsonb) TO workspace"
            )
        accounts = HostedAccounts(url("workspace"), pooled=True)
        try:
            accounts.verify()
        except ValueError:
            pass
        else:
            raise AssertionError("Unsafe direct ingestion accepted")
        finally:
            accounts.engine.dispose()
        print("Private workspace and separate shop passed")
    finally:
        if (shop / "name").exists():
            name = (shop / "name").read_text().strip()
            assert re.fullmatch("dip-shop-[0-9a-f]{16}", name)
            subprocess.run(["docker", "rm", "-fv", name + "-shop"], check=True)


if __name__ == "__main__":
    main()
