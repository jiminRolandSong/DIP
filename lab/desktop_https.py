"""Isolated desktop rehearsal. No production endpoint or Agent overrides."""

import hashlib
import os
import re
import secrets
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection
from pathlib import Path
from threading import Event
from unittest.mock import patch
from urllib.parse import urlencode

from installer import desktop

HOST = "workspace.dip.test"
ORIGIN = "https://" + HOST


def certificate(root: Path):
    cert, key = root / "desktop.crt", root / "desktop.key"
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
            "/CN=" + HOST,
            "-addext",
            "subjectAltName=DNS:" + HOST,
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    return cert, key


def interactive(root, code):
    # Confirm the listener and TLS identity without relying on machine DNS.
    with socket.create_connection(("127.0.0.1", 443), timeout=5) as raw:
        context = ssl.create_default_context(cafile=root / "desktop.crt")
        with context.wrap_socket(raw, server_hostname=HOST) as conn:
            conn.sendall(
                f"GET / HTTP/1.1\r\nHost: {HOST}\r\nConnection: close\r\n\r\n".encode()
            )
            if not conn.makefile("rb").readline(128).startswith(b"HTTP/1.1 200 "):
                raise RuntimeError("Local HTTPS landing unavailable")
    # Keep secrets out of command lines, terminal output and test reports.
    invitation = root / "invitation"
    with invitation.open("x") as file:
        file.write(code)
    print(f"Private synthetic lab at {ORIGIN}. Protected fixture folder: {root}")
    print("Use only inside the approved disposable lab. Stop with Enter.")
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        print("Closing the disposable HTTPS lab.")


def exercise(root, code):
    cert = root / "desktop.crt"
    context = ssl.create_default_context(cafile=cert)
    resolve = socket.getaddrinfo

    def local(host, port, *args, **kwargs):
        if host == HOST:
            if port != 443:
                raise ValueError("Unexpected desktop destination")
            host, port = "127.0.0.1", 8445
        return resolve(host, port, *args, **kwargs)

    cookie = ""

    def request(path, fields=None, expected=200):
        nonlocal cookie
        headers = {"Origin": ORIGIN}
        if cookie:
            headers["Cookie"] = cookie
        if fields:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn = HTTPSConnection(HOST, context=context, timeout=10)
        try:
            conn.request(
                "POST" if fields else "GET",
                path,
                urlencode(fields) if fields else None,
                headers,
            )
            response = conn.getresponse()
            assert response.status == expected, (path, response.status)
            if response.getheader("Set-Cookie"):
                cookie = response.getheader("Set-Cookie").split(";", 1)[0]
            return response.read().decode()
        finally:
            conn.close()

    with (
        patch.object(socket, "getaddrinfo", local),
        patch.dict(os.environ, HOME=str(root), SSL_CERT_FILE=str(cert)),
    ):
        assert "Invitation only" in request("/")
        request("/download", expected=401)
        auth = {"handle": "desktop_owner", "password": secrets.token_urlsafe()}
        request("/signup", auth | {"invitation": code}, 303)
        request("/logout", {"action": "logout"}, 303)
        request("/login", auth, 303)
        assert "Set up Windows Agent" in request("/")
        guide = request("/download")
        data = request("/download/DIP-Setup.exe").encode()
        digest = hashlib.sha256(data).hexdigest()
        assert f'name="release" value="{digest}"' in guide
        shop = root / "pc"
        keys = ["WSL", "postgresql", "desktop"]
        fields = [
            *keys,
            "55433",
            "shop",
            str(shop / "shop/server.crt"),
            (shop / "password").read_text(),
        ]
        assert desktop.desktop(HOST, ["test", *fields, ""]) == 0
        assert not (root / ".dip-desktop").exists()

        def register(alias):
            page = request(
                "/installations",
                {"action": "windows", "label": alias, "release": digest},
            )
            token = re.search(r'value="([\w-]{43})"', page)[1]
            receipt = re.search(r'href="(/connection/[a-f0-9-]{36})"', page)[1]
            assert "Waiting for agent" in request(receipt)
            return token, receipt

        first, initial = register("first")
        assert desktop.desktop(HOST, ["connect", *fields, first]) == 0
        assert "Sample verified" in request(initial)
        keys[2] = fields[2] = "recovery"
        assert desktop.desktop(HOST, ["test", *fields, ""]) == 0
        token, receipt = register("recovery")
        assert initial != receipt
        # Wrong trust must leave a resumable profile but no Workspace receipt.
        with patch.dict(os.environ, SSL_CERT_FILE=str(root / "server.crt")):
            assert desktop.desktop(HOST, ["connect", *fields, token]) == 6
        assert "Waiting for agent" in request(receipt)
        stop = Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(desktop.desktop, HOST, ["run", *keys], stop)
            try:
                deadline = time.monotonic() + 65
                while time.monotonic() < deadline:
                    if running.done():
                        raise RuntimeError(f"Early Agent exit {running.result()}")
                    status = request(receipt)
                    if "Sample verified" in status:
                        assert token not in status
                        break
                    time.sleep(2)
                else:
                    raise RuntimeError("No fresh scoped receipt after recovery")
            finally:
                stop.set()
            assert running.result(timeout=15) == 0
        print("Desktop TLS rejection, manual recovery and scoped receipt passed")
