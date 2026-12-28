"""Local workstation helper. No listener, daemon, provider access or network scan."""

import getpass
import os
import re
import stat
import subprocess
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

from dip.remote import Settings

SOCKET_DIRS = (Path("/run/postgresql"), Path("/tmp"))


def candidates(directories=SOCKET_DIRS):
    """Socket names are hints only. Do not connect, follow links or read PID files."""
    ports = set()
    incomplete = False
    for folder in directories:
        try:
            with os.scandir(folder) as entries:
                for index, entry in enumerate(entries):
                    if index >= 4096:
                        incomplete = True
                        break
                    match = re.fullmatch(r"\.s\.PGSQL\.([1-9][0-9]{0,4})", entry.name)
                    if (
                        match
                        and int(match[1]) <= 65535
                        and stat.S_ISSOCK(entry.stat(follow_symlinks=False).st_mode)
                    ):
                        ports.add(int(match[1]))
        except FileNotFoundError:
            continue
        except OSError:
            incomplete = True
    return sorted(ports), incomplete


def discover():
    ports, incomplete = candidates()
    print("Local PostgreSQL socket hints only. No connection attempted.")
    for port in ports:
        print(f"Candidate port {port}")
    if not ports:
        print("No socket found. Docker, Windows and TCP-only servers may be invisible.")
    if incomplete:
        print("Partial scan. Some directory entries could not be checked.")
    print("Verify the port and certificate independently. Never trust a socket name.")


def hidden(prompt):
    if not sys.stdin.isatty():
        raise ValueError
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        value = getpass.getpass(prompt)
    if not value or len(value) > 4096 or any(c in value for c in "\r\n\0"):
        raise ValueError
    return value


def attach(root: Path, name: str):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,31}", name):
        raise ValueError
    if (
        not root.is_absolute()
        or root.is_symlink()
        or root.stat().st_uid != os.getuid()
        or root.stat().st_mode & 0o077
        or not (root / "ready").is_file()
        or any((p / ".git").exists() for p in (root, *root.parents))
    ):
        raise ValueError
    profile = root / ("agent-" + name)
    if os.path.lexists(profile):
        print("Profile exists. Use verify or choose a fresh profile name.")
        return 2
    discover()
    print("Use only an authorized synthetic database with a dedicated observer.")
    port = int(input("Verified local TCP port: "))
    if port in (55432, 8444):
        raise ValueError
    config = Settings(
        host="localhost",
        engine="postgresql",
        port=port,
        database=input("Database name: ").strip(),
        endpoint="https://localhost:8444",
    )
    ca = Path(input("Absolute path to the target public CA: ")).expanduser()
    if not ca.is_absolute() or ca.is_symlink() or not ca.is_file():
        raise ValueError
    print(
        f"Read-only check on localhost:{port} as observer. Workspace on localhost:8444."
    )
    if (
        input("Type CHECK to install a private profile and check permissions: ")
        != "CHECK"
    ):
        return 1

    def agent(action, *args):
        return subprocess.run(
            ["./dip-agent", action, profile, *args], check=False
        ).returncode

    with TemporaryDirectory(dir=root) as private:
        password = Path(private) / "password"
        token = Path(private) / "token"
        for path, prompt in (
            (password, "Observer password: "),
            (token, "Installation token: "),
        ):
            value = hidden(prompt)
            if path == token and not re.fullmatch("[A-Za-z0-9_-]{43}", value):
                raise ValueError
            with path.open("x") as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(value)
        if agent(
            "install",
            "--host",
            config.host,
            "--port",
            str(port),
            "--database",
            config.database,
            "--endpoint",
            config.endpoint,
            "--target-ca",
            ca,
            "--cloud-ca",
            root / "web/server.crt",
            "--password-file",
            password,
            "--token-file",
            token,
        ):
            return 2
    if agent("doctor", "--receiver-tls"):
        print(
            "Profile retained. Review grants and TLS, then run verify. No sample sent."
        )
        return 2
    print(
        "The next step sends one heartbeat and a sample including health and session aggregates."
    )
    if input("Type SEND to submit to your local workspace: ") != "SEND":
        print("Installed only. Use sample when ready.")
        return 0
    return agent("run", "--health", "--sessions", "--once")


def main():
    try:
        if sys.argv[1:] == ["discover"]:
            discover()
            return 0
        if len(sys.argv) == 4 and sys.argv[1] == "attach":
            return attach(Path(sys.argv[2]), sys.argv[3])
    except (ValueError, OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        pass
    print("Setup stopped. Check the private workspace, terminal and input files.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
