"""Desktop-only local setup. Reuse the v2 Agent and adapters for all three locations."""

import hashlib
import json
import os
import re
import ssl
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dip.adapters.base import ProbeError
from dip.adapters.postgres import POWERS
from dip.agent import run_v2
from dip.origin import public_host
from dip.remote import Settings

NATIVE = os.name == "nt"


def private(path, fresh=False):
    if NATIVE:
        from dip.windows import private as secure

        secure(path, fresh=fresh)
    else:
        path.mkdir(mode=0o700, exist_ok=not fresh)
        if (
            path.resolve() != path
            or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o077
            or any((p / ".git").exists() for p in path.parents)
        ):
            raise ValueError


def profile_path(name):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,31}", name):
        raise ValueError
    base = Path(os.environ["LOCALAPPDATA"]) if NATIVE else Path.home()
    root = base / ".dip-desktop"
    private(root)
    return root / ("agent-" + name)


@contextmanager
def exclusive(path):
    with (path / "owner.lock").open("a+b") as lock:
        if NATIVE:
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def protect(data, *, decrypt=False):
    if NATIVE:
        from dip.windows import protect as dpapi

        return dpapi(data, decrypt=decrypt)
    return data


class InvalidCA(ValueError):
    pass


def read_ca(cert):
    if NATIVE:
        from dip.windows import local_path

        local_path(cert)
    if (
        not cert.is_absolute()
        or cert.is_symlink()
        or not cert.is_file()
        or cert.stat().st_size > 1048576
    ):
        raise ValueError
    pem = cert.read_bytes()
    if b"PRIVATE KEY" in pem:
        raise ValueError
    ssl.create_default_context(cadata=pem.decode("ascii"))
    return pem


def probe(config, password, cert):
    try:
        pem = read_ca(cert)
    except (ValueError, OSError) as exc:
        raise InvalidCA from exc
    adapter = config.adapter(password, str(cert))
    try:
        capabilities = adapter.probe()
        if capabilities.transactions != "available":
            raise ProbeError("unsupported")
        if config.engine == "postgresql":
            adapter.health_enabled = True
            adapter.sessions_enabled = True
        return adapter, hashlib.sha256(capabilities.source_id.encode()).hexdigest(), pem
    except BaseException:
        adapter.close()
        raise


def windows_listener(table: bytes, port: int) -> bool:
    # MIB_TCPTABLE has a DWORD count followed by 20-byte MIB_TCPROWs.
    count = int.from_bytes(table[:4], "little")
    if len(table) < 4 + count * 20:
        raise ValueError
    for i in range(4, 4 + count * 20, 20):
        if (
            int.from_bytes(table[i : i + 4], "little") == 2
            and table[i + 4 : i + 8] == b"\x7f\x00\x00\x01"
            and int.from_bytes(table[i + 8 : i + 10], "big") == port
        ):
            return True
    return False


def listener(port: int) -> bool:
    if not NATIVE:
        with Path("/proc/net/tcp").open(encoding="ascii") as rows:
            return any(
                len(fields := row.split()) >= 4
                and fields[3] == "0A"
                and fields[1] == f"0100007F:{port:04X}"
                for row in rows
            )
    import ctypes

    size = ctypes.c_uint32()
    read = ctypes.WinDLL("iphlpapi.dll", winmode=0x800).GetTcpTable
    if (
        read(None, ctypes.byref(size), False) != 122
        or not 4 <= size.value <= 8 * 1024 * 1024
    ):
        raise OSError
    table = ctypes.create_string_buffer(size.value)
    if read(table, ctypes.byref(size), False):
        raise OSError
    return windows_listener(table.raw, port)


def desktop(host, request, shutdown=None):
    if not isinstance(request, list) or not all(isinstance(v, str) for v in request):
        raise ValueError
    action, location, engine, name, *inputs = request
    if location not in (("Windows", "Docker") if NATIVE else ("WSL",)):
        raise ValueError
    host = public_host(host)
    if any(
        k.startswith("PG")
        or k in {"DATABASE_URL", "OBSERVER_PASSWORD", "DIP_AGENT_TOKEN"}
        for k in os.environ
    ):
        return 9
    if action == "listen":
        if (
            inputs
            or not re.fullmatch("[0-9]{1,5}", name)
            or not 1 <= int(name) <= 65535
            or int(name) in (55432, 8444)
        ):
            return 3
        try:
            return 11 if listener(int(name)) else 12
        except OSError:
            return 13
    if action == "run" and not inputs:
        try:
            path = profile_path(name)
        except (ValueError, OSError):
            return 10
        if not path.is_dir():
            return 4
        private(path)
        config_json, password, token, source, digest, original = json.loads(
            protect((path / "profile").read_bytes(), decrypt=True)
        )
        config = Settings.model_validate_json(config_json)
        if (
            config.endpoint != "https://" + host
            or config.engine != engine
            or original != location
            or config.host != "localhost"
        ):
            return 4
        cert = path / "target.crt"
        if hashlib.sha256(cert.read_bytes()).hexdigest() != digest:
            return 4
    elif action in ("test", "connect"):
        port, database, ca, password, token = inputs
        if (
            not password
            or len(password) > 4096
            or any(x in password for x in "\x00\n\r")
        ):
            raise ValueError
        if action == "connect" and not re.fullmatch("[A-Za-z0-9_-]{43}", token):
            raise ValueError
        config = Settings(
            engine=engine,
            host="localhost",
            database=database,
            port=int(port),
            endpoint="https://" + host,
        )
        if config.port in (55432, 8444):
            raise ValueError
        cert = Path(ca).expanduser()
        if action == "connect":
            path = profile_path(name)
            if os.path.lexists(path):
                return 4
    else:
        raise ValueError
    adapter, identity, pem = probe(config, password, cert)
    try:
        if action == "test":
            return 0
        if action == "connect":
            private(path, True)
            (path / "target.crt").write_bytes(pem)
            record = [
                config.model_dump_json(),
                password,
                token,
                identity,
                hashlib.sha256(pem).hexdigest(),
                location,
            ]
            (path / "profile").write_bytes(protect(json.dumps(record).encode()))
        elif identity != source:
            return 4
        with exclusive(path):
            if action == "run":
                delay = 16 - time.time() % 15
                if shutdown is None:
                    time.sleep(delay)
                elif shutdown.wait(delay):
                    return 0
            code = run_v2(
                adapter,
                token,
                ssl.create_default_context(),
                path,
                action == "connect",
                engine,
                endpoint=(host, 443),
                shutdown=shutdown,
            )
            return 6 if code else 0
    finally:
        adapter.close()


def watch_pipe(event):
    try:
        os.read(0, 1)
    finally:
        event.set()


def main():
    try:
        if not NATIVE:
            os.umask(0o077)
        raw = sys.stdin.buffer.readline(16385)
        if len(raw) > 16384:
            return 3
        request = json.loads(raw)
        shutdown = None
        if isinstance(request, list) and request[:1] == ["run"]:
            shutdown = Event()
            Thread(target=watch_pipe, args=(shutdown,), daemon=True).start()
        return desktop(
            Path(__file__).with_name("workspace.host").read_text(), request, shutdown
        )
    except InvalidCA:
        return 14
    except ProbeError as exc:
        if exc.grants:
            return 15 + POWERS.index(exc.grants[0])
        return {"denied": 7, "unsupported": 8}.get(exc.reason, 5)
    except KeyboardInterrupt:
        return 0
    except (ValueError, TypeError, OSError, RuntimeError, KeyError, OverflowError):
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
