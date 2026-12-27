"""Cloudflare ingress profile. Synthetic keys, clients and events only."""

import hashlib
import http.client
import json
import os
import re
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import textwrap
import threading
from base64 import urlsafe_b64encode
from contextlib import suppress
from pathlib import Path
from time import monotonic, sleep, time
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from dip import gateway, ingress
from dip.signing import AHEAD, PAST, Claim, Nonces, key, keyring
from dip.telemetry import HEARTBEAT, SAMPLES

ROOT = Path(__file__).parent.parent
HOST = "dip-ingress.example.workers.dev"
VECTORS = json.loads((ROOT / "worker/test/vectors.json").read_text())


def new_key(name):
    return f"{name}.{urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('=')}"


class Edge:
    """A Worker stand-in that can also misbehave."""

    def __init__(self, monkeypatch, *keys):
        self.keys = keys or (new_key("k1"),)
        self.token = secrets.token_urlsafe(32)
        self.digest = hashlib.sha256(self.token.encode()).hexdigest()
        self.upstream = Mock(return_value=201)
        monkeypatch.setattr(gateway, "forward", self.upstream)
        self.start()

    def start(self, warm=True):
        self.boundary = ingress.Signed(HOST, keyring(list(self.keys)))
        if warm:
            self.boundary.boot -= 60
        self.app = gateway.build(
            self.digest, ssl.create_default_context(), self.boundary
        )
        self.client = self.peer("127.0.0.1")

    def peer(self, host):
        return TestClient(
            self.app, client=(host, 1234), base_url="http://" + ingress.UPSTREAM
        )

    def headers(self, method, path, body=b"", *, using=None, authorization=None, **x):
        k = key(using or self.keys[0])
        if authorization is None:
            authorization = "Bearer " + self.token if method == "POST" else ""
        claim = Claim(
            **{
                "key": k.name,
                "timestamp": str(int(time())),
                "nonce": secrets.token_urlsafe(16),
                "host": HOST,
                "method": method,
                "path": path,
                "client": "192.0.2.10",
                "body": hashlib.sha256(body).hexdigest(),
                "authorization": authorization,
            }
            | x
        )
        result = {
            "X-DIP-Key": claim.key,
            "X-DIP-Timestamp": claim.timestamp,
            "X-DIP-Nonce": claim.nonce,
            "X-DIP-Client": claim.client,
            "X-DIP-Body": claim.body,
            "X-DIP-Signature": claim.sign(k.secret),
        }
        if method == "POST":
            result |= {
                "Authorization": authorization,
                "Content-Type": "application/json",
            }
        return result

    def get(self, path="/live.json", **x):
        return self.client.get(path, headers=self.headers("GET", path, **x)).status_code

    def post(self, body, path=SAMPLES, **x):
        headers = self.headers("POST", path, body, **x)
        return self.client.post(path, headers=headers, content=body).status_code


@pytest.fixture
def edge(monkeypatch):
    return Edge(monkeypatch)


def sample():
    return json.dumps(
        {
            "version": 2,
            "engine": "postgresql",
            "event_id": secrets.token_hex(16),
            "epoch": secrets.token_hex(16),
            "sequence": 2,
            "observed": int(time()),
            "status": "available",
            "tick": 1,
            "commits": 1,
            "rollbacks": 0,
            "restart": 10,
            "scope": "database",
            "target_time": int(time()),
            "activity": "available",
            "active": 8,
            "waits": 3,
        }
    ).encode()


@pytest.mark.parametrize("vector", VECTORS["valid"], ids=lambda v: v["name"])
def test_shared_vectors(vector):
    k = key(VECTORS["key"])
    claim = Claim(
        key=k.name,
        body=hashlib.sha256(vector["body"].encode()).hexdigest(),
        **{
            name: vector[name]
            for name in [
                "timestamp",
                "nonce",
                "host",
                "method",
                "path",
                "client",
                "authorization",
            ]
        },
    )
    assert claim.sign(k.secret) == vector["signature"]
    assert claim.verify({k.name: k.secret}, vector["signature"])


def test_valid_request_reaches_the_feed(edge):
    body = sample()
    assert edge.post(body) == 201
    path, sent, auth, _ = edge.upstream.call_args.args
    assert (path, sent, auth) == (SAMPLES, body, "Bearer " + edge.token)
    view = edge.client.get("/live.json", headers=edge.headers("GET", "/live.json"))
    assert view.json()["points"][0][1:3] == [8, 3]


def test_duplicate_delivery_is_shown_once(edge):
    body = sample()
    assert edge.post(body) == 201
    edge.upstream.return_value = 200
    assert edge.post(body) == 200  # New signature, same event.
    view = edge.client.get("/live.json", headers=edge.headers("GET", "/live.json"))
    assert len(view.json()["points"]) == 1


def test_revoked_or_unknown_token(edge):
    edge.upstream.return_value = 401
    assert edge.post(sample()) == 401
    edge.upstream.reset_mock()
    # A valid Worker signature does not replace the installation token.
    assert edge.post(sample(), authorization="Bearer " + "a" * 43) == 401
    edge.upstream.assert_not_called()


@pytest.mark.parametrize(
    "header",
    ["Key", "Timestamp", "Nonce", "Client", "Body", "Signature"],
)
def test_missing_changed_or_repeated_header(edge, header):
    name = "X-DIP-" + header
    good = edge.headers("GET", "/live.json")
    changed = {
        "Key": "k2",
        "Timestamp": str(int(good["X-DIP-Timestamp"]) - 1),
        "Nonce": "A" * 22,
        "Client": "192.0.2.11",
        "Body": "0" * 64,
        "Signature": "0" * 64,
    }[header]
    missing = {k: v for k, v in good.items() if k != name}
    for headers in (missing, good | {name: changed}, good | {name: ""}):
        assert edge.client.get("/live.json", headers=headers).status_code == 403
    repeated = [*good.items(), (name, good[name])]
    assert edge.client.get("/live.json", headers=repeated).status_code == 403
    assert edge.client.get("/live.json", headers=good).status_code == 200


def test_signature_binds_method_path_host_and_token(edge):
    body = sample()
    signed = edge.headers("POST", SAMPLES, body)
    assert edge.client.post(HEARTBEAT, headers=signed, content=body).status_code == 403
    assert edge.client.get("/live.json", headers=signed).status_code == 403
    other = signed | {"Authorization": "Bearer " + "a" * 43}
    assert edge.client.post(SAMPLES, headers=other, content=body).status_code == 403
    assert edge.post(body, host="other.example.workers.dev") == 403
    assert edge.post(body, using=new_key("k1")) == 403
    edge.upstream.assert_not_called()


def test_modified_body(edge):
    body = sample()
    headers = edge.headers("POST", SAMPLES, body)
    changed = body.replace(b'"active": 8', b'"active": 9')
    assert (
        edge.client.post(SAMPLES, headers=headers, content=changed).status_code == 403
    )
    # The failed attempt used up its nonce.
    assert edge.client.post(SAMPLES, headers=headers, content=body).status_code == 403
    edge.upstream.assert_not_called()


def test_freshness(edge, monkeypatch):
    now = int(time())
    monkeypatch.setattr(ingress, "time", lambda: now)
    for offset, code in [
        (-PAST - 1, 403),
        (-PAST, 200),
        (AHEAD, 200),
        (AHEAD + 1, 403),
    ]:
        assert edge.get(timestamp=str(now + offset)) == code
    for value in ("", "0", "1e9", f"{now}.0", f"+{now}", str(now * 1000)):
        assert edge.get(timestamp=value) == 403


def test_replay(edge):
    body = sample()
    headers = edge.headers("POST", SAMPLES, body)
    codes = [
        edge.client.post(SAMPLES, headers=headers, content=body).status_code
        for _ in range(3)
    ]
    assert codes == [201, 403, 403]
    assert edge.upstream.call_count == 1


def test_replay_memory_is_bounded_and_never_forgets_early():
    seen = Nonces(limit=2)
    assert seen.add("a", 100) and seen.add("b", 100)
    assert not seen.add("c", 100 + PAST + AHEAD)
    assert "a" in seen
    assert seen.add("c", 100 + PAST + AHEAD + 1)
    assert "a" not in seen and len(seen.seen) == len(seen.order) == 1


def test_full_replay_memory_fails_closed(edge):
    edge.boundary.nonces = Nonces(limit=1)
    assert edge.get() == 200
    assert edge.get() == 503


def test_quota_bounds_the_replay_memory():
    # 40 reads and 12 writes a second, for every second a nonce is held.
    assert Nonces().limit > (40 + 12) * (PAST + AHEAD + 2)


def test_restart_refuses_what_the_old_process_accepted(edge, monkeypatch):
    now = int(time())
    clock = Mock(return_value=now)
    monkeypatch.setattr(ingress, "time", clock)
    old = edge.headers("GET", "/live.json", timestamp=str(now + AHEAD))
    assert edge.client.get("/live.json", headers=old).status_code == 200
    edge.start(warm=False)
    # 503 is retryable, so an agent keeps its credential and queue.
    assert edge.client.get("/live.json", headers=old).status_code == 503
    clock.return_value = now + AHEAD + 1
    assert edge.client.get("/live.json", headers=old).status_code == 503
    assert edge.get(timestamp=str(now + AHEAD + 1)) == 200


def test_untrusted_identity_headers(edge, monkeypatch):
    monkeypatch.setattr(gateway, "monotonic", lambda: 1)
    for i in range(17):
        headers = edge.headers("GET", "/live.json") | {
            "X-Forwarded-For": f"198.51.100.{i}",
            "CF-Connecting-IP": f"198.51.100.{i}",
            "Forwarded": f"for=198.51.100.{i}",
            "X-Forwarded-Proto": "https",
            "X-Real-IP": f"198.51.100.{i}",
        }
        code = edge.client.get("/live.json", headers=headers).status_code
        assert code == (200 if i < 16 else 429)
    assert edge.get(client="192.0.2.11") == 200


def test_forwarded_headers_are_not_credentials(edge):
    headers = {
        "X-Forwarded-For": "192.0.2.10",
        "X-Forwarded-Proto": "https",
        "CF-Connecting-IP": "192.0.2.10",
        "CF-Worker": "example.workers.dev",
    }
    assert edge.client.get("/live.json", headers=headers).status_code == 403


@pytest.mark.parametrize("client", ["", "invalid", "0.0.0.0", "fe80::1%eth0"])
def test_signed_but_invalid_client(edge, client):
    assert edge.get(client=client) == 403


def test_only_loopback_with_the_fixed_host(edge):
    for peer in ("10.0.0.2", "::1", "192.0.2.1"):
        client = edge.peer(peer)
        headers = edge.headers("GET", "/live.json")
        assert client.get("/live.json", headers=headers).status_code == 403
    headers = edge.headers("GET", "/live.json") | {"Host": HOST}
    assert edge.client.get("/live.json", headers=headers).status_code == 403


def test_ipv6_subscriber_shares_one_quota(edge, monkeypatch):
    monkeypatch.setattr(gateway, "monotonic", lambda: 1)
    for i in range(16):
        assert edge.get(client=f"2001:db8:0:1::{i + 1:x}") == 200
    assert edge.get(client="2001:db8:0:1:ffff::1") == 429
    assert edge.get(client="2001:db8:0:2::1") == 200


def test_unsigned_noise_uses_no_quota(edge, monkeypatch):
    monkeypatch.setattr(gateway, "monotonic", lambda: 1)
    for _ in range(100):
        assert edge.client.get("/live.json").status_code == 403
    assert edge.get() == 200


def test_oversized_and_encoded_payloads(edge):
    assert edge.post(b"x" * 2049, HEARTBEAT) == 413
    assert edge.post(b"x" * 20481) == 413
    headers = edge.headers("POST", SAMPLES, b"{}") | {"Content-Encoding": "gzip"}
    assert edge.client.post(SAMPLES, headers=headers, content=b"{}").status_code == 415
    edge.upstream.assert_not_called()


def test_unknown_route_even_when_signed(edge):
    for path in ("/docs", "/api/v1/health", "/ready", "/live%2ejson"):
        assert edge.get(path) == 404


def test_key_rotation(monkeypatch):
    old, new = new_key("k1"), new_key("k2")
    edge = Edge(monkeypatch, old)
    assert (edge.get(using=old), edge.get(using=new)) == (200, 403)
    edge.keys = (old, new)
    edge.start()
    assert (edge.get(using=old), edge.get(using=new)) == (200, 200)
    edge.keys = (new,)
    edge.start()
    assert (edge.get(using=old), edge.get(using=new)) == (403, 200)


def test_keyring_rejects_ambiguity():
    value = new_key("k1")
    for values in (
        [],
        [value, value],
        [value, "k2." + value[3:]],
        [value, new_key("k1")],
        [new_key(f"k{i}") for i in range(3)],
        ["short.key"],
        ["K1." + "a" * 43],
    ):
        with pytest.raises(ValueError):
            keyring(values)
    assert value[3:] not in repr(key(value))


# Service configuration


@pytest.fixture
def env(certificate):
    return {
        "RAILWAY_ENVIRONMENT_NAME": "staging",
        "RAILWAY_SERVICE_NAME": "dip-ingress",
        "DIP_PUBLIC_HOST": HOST,
        "DIP_DEMO_SHA256": "a" * 64,
        "DIP_INGRESS_KEY": new_key("k1"),
        "DIP_RECEIVER_CA_PEM": certificate("dip-receiver.railway.internal")[
            0
        ].read_text(),
        "TUNNEL_TOKEN": "synthetic" * 10,
    }


@pytest.fixture
def certificate(tmp_path):
    def issue(name):
        base = tmp_path / secrets.token_hex(4)
        cert, private = base.with_suffix(".crt"), base.with_suffix(".key")
        subprocess.run(
            f"openssl req -new -x509 -nodes -days 1 -subj /CN={name} "
            f"-addext subjectAltName=DNS:{name} -keyout {private} -out {cert}".split(),
            check=True,
            capture_output=True,
        )
        return cert, private

    return issue


def test_configuration(env):
    app, token = ingress.configure(env)
    assert app and token == env["TUNNEL_TOKEN"]
    ingress.configure(env | {"DIP_INGRESS_KEY_NEXT": new_key("k2")})


@pytest.mark.parametrize(
    "change",
    [
        {"RAILWAY_ENVIRONMENT_NAME": "production"},
        {"RAILWAY_SERVICE_NAME": "dip-gateway"},
        {"RAILWAY_PUBLIC_DOMAIN": "demo.up.railway.app"},
        {"RAILWAY_TCP_PROXY_DOMAIN": "proxy.example"},
        {"DIP_PUBLIC_HOST": "dip.example.com"},
        {"DIP_EDGE_PEERS": "192.0.2.1"},
        {"CLOUDFLARE_API_TOKEN": "x"},
        {"CF_API_KEY": "x"},
        {"RECEIVER_PASSWORD": "x"},
        {"DATABASE_URL": "x"},
        {"DIP_AGENT_TOKEN": "x"},
        {"TUNNEL_TOKEN": "short"},
        {"DIP_INGRESS_KEY": "short"},
    ],
    ids=lambda c: next(iter(c)),
)
def test_unsafe_configuration(env, change):
    with pytest.raises(ValueError):
        ingress.configure(env | change)


# Receiver certificate. Real TLS on a local socket.


@pytest.mark.parametrize(
    ("served", "trusted", "expected"),
    [
        ("dip-receiver.railway.internal", "same", 201),
        ("dip-receiver.railway.internal", "other", 502),
        ("wrong.railway.internal", "same", 502),
    ],
    ids=["valid", "untrusted-ca", "wrong-name"],
)
def test_receiver_certificate(monkeypatch, certificate, served, trusted, expected):
    cert, private = certificate(served)
    ca = cert if trusted == "same" else certificate(served)[0]
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, private)
    received = []

    def serve(listener):
        raw, _ = listener.accept()
        with raw:
            try:
                with context.wrap_socket(raw, server_side=True) as conn:
                    while not b"".join(received).endswith(b"{}"):
                        received.append(conn.recv(4096))
                    conn.sendall(b"HTTP/1.1 201 Created\r\nContent-Length: 0\r\n\r\n")
            except OSError:
                pass  # The client refused the certificate.

    connect = socket.create_connection
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(5)
        thread = threading.Thread(target=serve, args=(listener,))
        thread.start()
        monkeypatch.setattr(
            socket,
            "create_connection",
            lambda _, *a, **k: connect(listener.getsockname(), *a, **k),
        )
        trust = gateway.receiver_trust(ca.read_text())
        code = gateway.forward(HEARTBEAT, b"{}", "Bearer synthetic", trust)
        thread.join(5)
    assert code == expected
    assert bool(received) == (expected == 201)  # No token before verification.


# Process lifecycle. The stub replaces only the cloudflared binary.

RUNNER = """
import asyncio, sys
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route
from dip import ingress
port, ingress.METRICS, startup = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
app = Starlette(routes=[Route("/", lambda r: Response("ok"))])
command = [sys.executable, "-c", sys.argv[4], sys.argv[2]]
env = {"TUNNEL_TOKEN": "x"}
raise SystemExit(asyncio.run(
    ingress.supervise(app, command, env, port=port, startup=startup)))
"""
STUB = """
import http.server, os, sys
class Ready(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
    def log_message(self, *a): pass
print("tunnel", os.getpid(), sorted(os.environ), flush=True)
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), Ready).serve_forever()
"""


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


@pytest.fixture
def run():
    started = []

    def start(stub=STUB, startup=10, port=None):
        port = port or free_port()
        args = [str(port), str(free_port()), str(startup), textwrap.dedent(stub)]
        process = subprocess.Popen(
            [sys.executable, "-c", RUNNER, *args],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        started.append(process)
        return process, port

    yield start
    for process in started:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()


def until(process, text):
    lines = []
    for line in process.stdout:
        lines.append(line)
        if text in line:
            return "".join(lines)
    raise AssertionError("".join(lines))


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_clean_stop(run):
    process, port = run()
    output = until(process, "Tunnel connected")
    # The child sees its own token and nothing else from the parent.
    seen = set(
        re.search(r"tunnel \d+ \[(.*)\]", output)[1].replace("'", "").split(", ")
    )
    assert seen <= {"TUNNEL_TOKEN", "LC_CTYPE"}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    conn.request("GET", "/")
    response = conn.getresponse()
    assert (response.status, response.headers["connection"]) == (200, "close")
    process.send_signal(signal.SIGTERM)
    rest, _ = process.communicate(timeout=20)
    assert process.returncode == 0, rest
    assert not alive(int(re.search(r"tunnel (\d+)", output)[1]))


def test_tunnel_death_stops_the_gateway(run):
    process, port = run()
    output = until(process, "Tunnel connected")
    os.kill(int(re.search(r"tunnel (\d+)", output)[1]), signal.SIGKILL)
    process.communicate(timeout=20)
    assert process.returncode == 1
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), 1)


def test_tunnel_that_never_connects(run):
    begin = monotonic()
    process, _ = run("import time; time.sleep(60)", startup=1)
    output, _ = process.communicate(timeout=20)
    assert process.returncode == 1 and "did not connect" in output
    assert monotonic() - begin < 15


def test_stubborn_tunnel_is_killed(run):
    process, _ = run(
        "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + STUB
    )
    output = until(process, "Tunnel connected")
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=20)
    assert process.returncode == 0
    assert not alive(int(re.search(r"tunnel (\d+)", output)[1]))


def test_restart_on_the_same_port(run):
    process, port = run()
    until(process, "Tunnel connected")
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=20)
    again, _ = run(port=port)
    until(again, "Tunnel connected")
    sleep(0.1)
    assert again.poll() is None


def test_loopback_listener_only():
    source = (ROOT / "dip/ingress.py").read_text()
    assert "0.0.0.0" not in source
    command = " ".join(ingress.CLOUDFLARED)
    assert f"--metrics 127.0.0.1:{ingress.METRICS}" in command
    assert "token" not in command


def test_worker_serves_the_gateway_security_headers():
    lines = (ROOT / "worker/_headers").read_text().splitlines()
    assert lines[0] == "/*"
    assert dict(line.strip().split(": ", 1) for line in lines[1:]) == gateway.SECURITY


def test_signed_measured_profile(edge, env):
    env.update(
        DIP_DEMO_METRICS="1", DIP_DEMO_SHA256=edge.digest, DIP_INGRESS_KEY=edge.keys[0]
    )
    with pytest.MonkeyPatch.context() as clock:
        clock.setattr(ingress, "time", lambda: time() - 120)
        edge.app, _ = ingress.configure(env)
    edge.client = edge.peer("127.0.0.1")
    event = json.loads(sample())
    event.update(
        health={
            "connections": 7,
            "max_connections": 100,
            "hits": 5,
            "reads": 2,
            "deadlocks": 1,
            "temp_files": 0,
            "temp_bytes": 0,
            "size_error": "denied",
        },
        sessions={
            "visibility": "database",
            "running": 1,
            "idle": 4,
            "idle_tx": 1,
            "other": 0,
            "long_queries": 0,
            "long_transactions": 1,
            "oldest_query_s": 4,
            "oldest_transaction_s": 61,
            "lock_waiters": 1,
            "links": [
                {
                    "blocker": 6,
                    "waiter": 3,
                    "wait_ms": None,
                    "idle_transaction": True,
                    "transaction_s": 61,
                }
            ],
        },
    )

    def read():
        path = "/live.json"
        return edge.client.get(path, headers=edge.headers("GET", path))

    body = json.dumps(event).encode()
    assert edge.post(body, authorization="Bearer " + "x" * 43) == 401
    assert edge.post(json.dumps(event | {"sql": "private"}).encode()) == 422
    edge.upstream.return_value = 403
    assert edge.post(body) == 403
    assert read().json()["measured"] is None
    edge.upstream.return_value = 201
    assert edge.post(body) == 201
    assert edge.upstream.call_args.args[1] == body
    response = read()
    assert len(response.content) <= 8192
    assert all(
        k not in response.text
        for k in (
            event["epoch"],
            event["event_id"],
            edge.token,
            "private",
            "observed",
        )
    )
    metrics = response.json()["measured"]
    assert metrics["health"]["size_error"] == "denied"
    assert metrics["links"] == [[1, 2, None, True, 61]]
    assert response.json()["week"][0][1:] == [1, 1, 1, 1]
