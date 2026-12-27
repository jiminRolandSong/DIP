"""Local TLS acknowledgment fixture for disposable PostgreSQL only."""

import json
import ssl
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from deploy.sign_agent import build
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample


def check(root, port):
    seen = []
    failed = []
    delivered = []
    slots = set()
    token = (root / "token").read_text().strip()
    password = (root / "profile" / "password").read_bytes().strip()

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            assert self.headers["Authorization"] == f"Bearer {token}"
            assert password not in body and token.encode() not in body
            model = {HEARTBEAT: Heartbeat, SAMPLES: Sample}[self.path]
            assert model.model_validate_json(body).status == "available"
            seen.append(self.path)
            status = 201
            if self.path == SAMPLES:
                sample = model.model_validate_json(body)
                uid = sample.event_id
                if not failed:
                    failed.append(uid)
                    # Simulate a transport failure before acknowledgment.
                    self.close_connection = True
                    return
                else:
                    slots.add(sample.observed // 15)
                    delivered.append(uid)
            self.send_response(status)
            self.end_headers()

    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # The TLS-only doctor closes before HTTP. Avoid sending post-handshake tickets.
    tls.num_tickets = 0
    tls.load_cert_chain(root / "cloud.crt", root / "cloud.key")
    with HTTPServer(("127.0.0.1", 0), Receiver) as server:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:

            def command(action, *args, expected=0):
                result = subprocess.run(
                    ["./dip-agent", action, str(root / "loopback"), *args],
                    check=False,
                    timeout=25,
                )
                assert result.returncode == expected, (action, result.returncode)

            command(
                "install",
                "--host",
                "localhost",
                "--port",
                port,
                "--database",
                "postgres",
                "--endpoint",
                f"https://localhost:{server.server_port}",
                "--target-ca",
                root / "server.crt",
                "--cloud-ca",
                root / "cloud.crt",
                "--password-file",
                root / "profile/password",
                "--token-file",
                root / "token",
            )
            command("doctor", "--receiver-tls")
            assert not seen
            command("run", "--once", expected=1)
            assert seen == [HEARTBEAT, SAMPLES] and failed and not delivered
            key = Ed25519PrivateKey.generate()
            public = root / "release.pem"
            public.write_bytes(
                key.public_key().public_bytes(
                    Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
                )
            )
            bundle = root / "candidate.dip"
            bundle.write_bytes(build(key, "0.2.0"))
            command("trust", "--key", public)
            command("update", "--verify", bundle)
            command("update", "--apply", bundle)
            health = root / "loopback/data/health.json"
            assert json.loads(health.read_text())["queued"] == 1
            # Distinct 15s slots are required by the v2 receiver.
            time.sleep(max(2.1, 15.1 - time.time() % 15))
            command("run", "--once")
            assert len(set(delivered)) == len(delivered) == 2 and failed[0] in delivered
            assert len(slots) == 2
            assert json.loads(health.read_text())["queued"] == 0
            command("status")
            command("rollback")
            command("doctor", "--receiver-tls")
            command("uninstall")
            command("run", "--once", expected=2)
            command("restore")
            assert len(delivered) == 2
            print(
                "Verified queued event recovery across signed update and profile preservation on rollback"
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
