"""Trusted Linux launcher for offline, per-installation agent releases."""

import argparse
import base64
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

BASE = "0.1.0"
FILES = tuple(
    "dip/" + name + ".py"
    for name in (
        "__init__",
        "agent",
        "cli",
        "config",
        "counters",
        "disk",
        "hosted",
        "origin",
        "preflight",
        "remote",
        "spool",
        "telemetry",
        "adapters/__init__",
        "adapters/base",
        "adapters/mysql",
        "adapters/postgres",
    )
)
LIMIT = 1024 * 1024
MANAGEMENT = ("version", "trust", "update", "rollback", "uninstall", "restore")
STATE = "release.json"


def compatibility():
    lock = Path(__file__).with_name("uv.lock").read_bytes()
    return {
        "product": "dip-agent",
        "format": 1,
        "wire": 2,
        "spool": 1,
        "python": "3.12",
        "lock": hashlib.sha256(lock).hexdigest(),
    }


def version(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", value
    ):
        raise ValueError("Invalid version")
    return tuple(map(int, value.split(".")))


def read(path, limit):
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Regular file required")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File too large")
    return data


def public(raw):
    key = load_pem_public_key(raw)
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("Expected Ed25519")
    return key


def verify(key, blob):
    if not 64 < len(blob) <= LIMIT:
        raise ValueError("Invalid package length")
    signature, body = blob[:64], blob[64:]
    key.verify(signature, body)
    package = json.loads(body)
    if (
        not isinstance(package, dict)
        or set(package) != {"compatibility", "version", "files"}
        or package["compatibility"] != compatibility()
    ):
        raise ValueError("Incompatible package")
    version(package["version"])
    sources = package["files"]
    if not isinstance(sources, dict) or set(sources) != set(FILES):
        raise ValueError("Unexpected file set")
    for name in FILES:
        if not isinstance(sources[name], str):
            raise TypeError("Invalid source")
        compile(sources[name], name, "exec", dont_inherit=True)
    return package


@contextmanager
def staged(package):
    with TemporaryDirectory(prefix="dip-release-") as tmp:
        for name in FILES:
            path = Path(tmp, name)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(package["files"][name], encoding="utf8")
        yield tmp


def execute(package, args, fd, smoke=False):
    with staged(package) as tmp:
        script = (
            "import sys; sys.path.insert(0,sys.argv.pop(1)); from dip.cli import main; "
        )
        script += (
            "import inspect; inspect.signature(main).bind()"
            if smoke
            else "raise SystemExit(main())"
        )
        return subprocess.run(
            [sys.executable, "-IB", "-c", script, tmp, *args],
            pass_fds=(fd,),
            timeout=20 if smoke else None,
            check=False,
            **(
                {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
                if smoke
                else {}
            ),
        ).returncode


def save(root, state, fd):
    with NamedTemporaryFile(dir=root, delete=False) as out:
        try:
            out.write(json.dumps(state).encode())
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, root / STATE)
        finally:
            Path(out.name).unlink(missing_ok=True)
    os.fsync(fd)


def options(argv):
    parser = argparse.ArgumentParser(prog="dip-agent", allow_abbrev=False)
    parser.add_argument("action", choices=MANAGEMENT)
    parser.add_argument("directory", type=Path)
    if argv[0] == "trust":
        parser.add_argument("--key", type=Path, required=True)
    if argv[0] == "update":
        modes = parser.add_mutually_exclusive_group(required=True)
        for name in ("check", "verify", "apply"):
            modes.add_argument("--" + name, action="store_true")
        parser.add_argument("bundle", type=Path)
    return parser.parse_args(argv)


def dispatch(argv):
    import fcntl

    from dip import cli

    if not argv or argv[0] in ("--help", "-h"):
        print(
            "Offline management: version, trust, update, rollback, uninstall, restore"
        )
        return cli.main(argv)
    if argv[0] == "install":
        return cli.main(argv)
    manage = argv[0] in MANAGEMENT
    args = options(argv) if manage else cli.parse_args(argv)
    root = args.directory
    for path in (root, root / "profile", root / "data"):
        cli.private(path)

    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        write = manage and (
            args.action not in ("version", "update") or getattr(args, "apply", False)
        )
        fcntl.flock(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        return locked(root, fd, args, argv, manage, cli)
    finally:
        os.close(fd)


def locked(root, fd, args, argv, manage, cli):
    path = root / STATE
    state = {
        "key": None,
        "active": None,
        "prior": None,
        "can_rollback": False,
        "highest": BASE,
        "disabled": False,
    }
    if os.path.lexists(path):
        loaded = json.loads(read(path, 3 * LIMIT))
        if not isinstance(loaded, dict) or set(loaded) != set(state):
            raise ValueError("Invalid state")
        state = loaded
    action = args.action if manage else None
    if action in ("uninstall", "restore"):
        state["disabled"] = action == "uninstall"
        save(root, state, fd)
        print(
            "Disabled. All files retained."
            if state["disabled"]
            else "Enabled. No agent started."
        )
        return 0
    if action == "trust":
        if state["key"] is not None:
            raise ValueError("Trust already pinned")
        raw = read(args.key, 4096)
        key = public(raw)
        state["key"] = base64.b64encode(key.public_bytes_raw()).decode()
        save(root, state, fd)
        print(
            "Pinned Ed25519 SHA256", hashlib.sha256(key.public_bytes_raw()).hexdigest()
        )
        return 0
    key = (
        Ed25519PublicKey.from_public_bytes(
            base64.b64decode(state["key"], validate=True)
        )
        if state["key"]
        else None
    )

    def decode(value):
        if value is None:
            return None
        if key is None:
            raise ValueError("Missing trust")
        return verify(key, base64.b64decode(value, validate=True))

    if action == "rollback":
        if not state["can_rollback"]:
            raise ValueError("No previous version")
        previous = decode(state["prior"])
        if previous and execute(previous, [], fd, smoke=True):
            raise ValueError("Rollback preflight failed")
        state.update(active=state["prior"], prior=None, can_rollback=False)
        save(root, state, fd)
        print("Restored", previous["version"] if previous else BASE)
        return 0
    active = decode(state["active"])
    current = active["version"] if active else BASE
    if action == "version":
        print("DIP Agent", current, "disabled" if state["disabled"] else "enabled")
        return 0
    if action == "update":
        if key is None:
            raise ValueError("Missing trust")
        blob = read(args.bundle, LIMIT)
        package = verify(key, blob)
        candidate = package["version"]
        newer = version(candidate) > max(version(current), version(state["highest"]))
        if args.verify:
            print("Verified", candidate)
            return 0
        if args.check:
            print("Available" if newer else "Not newer", candidate)
            return 0
        if not newer or execute(package, [], fd, smoke=True):
            raise ValueError("Candidate refused")
        state.update(
            active=base64.b64encode(blob).decode(),
            prior=state["active"],
            highest=candidate,
            can_rollback=True,
        )
        save(root, state, fd)
        print("Activated", candidate)
        return 0
    if state["disabled"]:
        print("Installation disabled.")
        return 2
    return execute(active, argv, fd) if active else cli.main(argv)


def main(argv):
    try:
        return dispatch(argv)
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        InvalidSignature,
        SyntaxError,
        RecursionError,
        subprocess.TimeoutExpired,
    ):
        print(
            "Operation refused. Check installation lock, state, pinned key, signature and compatibility.",
            file=sys.stderr,
        )
        return 2
