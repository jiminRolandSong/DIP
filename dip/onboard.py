"""Local workstation helper. No listener, daemon, provider access or network scan."""

import getpass
import os
import re
import stat
import subprocess
import sys
import time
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


def profile_path(root: Path, name: str) -> Path:
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,31}", name):
        raise ValueError
    if (
        not root.is_absolute()
        or root.resolve() != root
        or not root.is_dir()
        or root.stat().st_uid != os.getuid()
        or root.stat().st_mode & 0o077
        or any((p / ".git").exists() for p in (root, *root.parents))
    ):
        raise ValueError
    profile = root / ("agent-" + name)
    if profile.is_symlink():
        raise ValueError
    return profile


SYSTEM_CA = Path("/etc/ssl/certs/ca-certificates.crt")


def attach(root: Path, name: str, *, origin: str | None = None):
    cloud_ca = root / "web/server.crt"
    if origin is not None:
        from dip.origin import public_host

        host = public_host(origin.removeprefix("https://"))
        if origin != "https://" + host:
            raise ValueError
        print(f"Private destination: {origin}")
        if input("Enter the hostname from your independent operator invite: ") != host:
            print("Destination mismatch. Nothing installed or sent.")
            return 2
        if os.name != "posix":
            print("Use the Windows Agent or run the terminal installer inside Ubuntu.")
            return 2
        if not SYSTEM_CA.is_file():
            raise ValueError
        root.mkdir(mode=0o700, exist_ok=True)
        cloud_ca = SYSTEM_CA
    profile = profile_path(root, name)
    if origin is None and not (root / "ready").is_file():
        raise ValueError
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
        endpoint=origin or "https://localhost:8444",
    )
    ca = Path(input("Absolute path to the target public CA: ")).expanduser()
    if not ca.is_absolute() or ca.is_symlink() or not ca.is_file():
        raise ValueError
    print(
        f"Read-only check on localhost:{port} as observer. Workspace at {config.endpoint}."
    )
    if (
        input("Type CHECK to install a private profile and check permissions: ")
        != "CHECK"
    ):
        return 1

    if install_verified(profile, config, ca, cloud_ca, hidden):
        return 2
    print(
        "The next step sends one heartbeat and a sample including health and session aggregates."
    )
    if input(f"Type SEND to submit to {config.endpoint}: ") != "SEND":
        print("Installed only. Use sample when ready.")
        return 0
    return first_sample(profile)


def first_sample(profile):
    return subprocess.run(
        ["./dip-agent", "run", profile, "--health", "--sessions", "--once"], check=False
    ).returncode


def install_verified(profile, config, ca, cloud_ca, read_secret):
    root = profile.parent
    port = config.port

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
            value = read_secret(prompt)
            if not value or len(value) > 4096 or any(c in value for c in "\r\n\0"):
                raise ValueError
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
            cloud_ca,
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
    return 0


def cloud_main(args):
    """No local server or Docker dependency. No endpoint overrides after install."""
    try:
        if args == ["discover"]:
            discover()
            return 0
        root = Path.home() / ".dip-cloud"
        if len(args) == 3 and args[0] == "connect":
            return attach(root, args[2], origin=args[1])
        actions = {
            "verify": "doctor",
            "status": "status",
            "pause": "uninstall",
            "resume": "restore",
            "sample": "run",
            "run": "run",
        }
        if len(args) != 2 or args[0] not in actions:
            print(
                "Usage: ./dip-cloud connect https://HOST PROFILE | discover | verify|status|sample|run|pause|resume PROFILE"
            )
            return 2
        action, name = args
        profile = profile_path(root, name)
        if not profile.is_dir():
            raise ValueError
        if action in ("verify", "sample", "run"):
            check = subprocess.run(
                ["./dip-agent", "doctor", profile, "--receiver-tls"], check=False
            )
            if check.returncode or action == "verify":
                return check.returncode
        cmd = ["./dip-agent", actions[action], profile]
        if action in ("sample", "run"):
            if (profile / "data/health.json").exists():
                print("Waiting for the next 15-second window.", flush=True)
                time.sleep(16 - time.time() % 15)
            cmd.extend(["--health", "--sessions"])
            if action == "sample":
                cmd.append("--once")
        os.execv(cmd[0], cmd)
    except (ValueError, OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print(
            "Setup stopped. Check the verified HTTPS origin, private profile, CA files and terminal."
        )
        return 2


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
