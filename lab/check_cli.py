"""Local TLS acknowledgment fixture for disposable PostgreSQL only."""

import ssl
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample


def check(root, port):
    seen = []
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
            self.send_response(201)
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

            def command(action, *args):
                subprocess.run(
                    ["./dip-agent", action, str(root / "loopback"), *args],
                    check=True,
                    timeout=25,
                )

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
            command("run", "--once")
            assert seen == [HEARTBEAT, SAMPLES]
            command("status")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
