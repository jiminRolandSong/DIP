"""Installed Linux entry point. The Windows wizard passes a single private stdin message."""

import json
import os
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dip import onboard
from dip.origin import public_host
from dip.remote import Settings


def connect(host, data):
    name, port, database, ca, password, token = data
    if not all(isinstance(value, str) for value in data):
        raise ValueError
    config = Settings(
        host="localhost",
        engine="postgresql",
        port=int(port),
        database=database,
        endpoint="https://" + public_host(host),
    )
    cert = Path(ca).expanduser()
    if (
        config.port in (55432, 8444)
        or not cert.is_absolute()
        or cert.is_symlink()
        or not cert.is_file()
    ):
        return 3
    root = Path.home() / ".dip-cloud"
    root.mkdir(mode=0o700, exist_ok=True)
    profile = onboard.profile_path(root, name)
    if os.path.lexists(profile):
        return 4
    values = iter((password, token))
    if onboard.install_verified(
        profile, config, cert, onboard.SYSTEM_CA, lambda _: next(values)
    ):
        return 5
    return 6 if onboard.first_sample(profile) else 0


def main():
    try:
        os.chdir(Path(__file__).resolve().parent)
        if len(sys.argv) == 3 and sys.argv[1] == "run":
            root = Path.home() / ".dip-cloud"
            profile = onboard.profile_path(root, sys.argv[2])
            cfg = Settings.model_validate(
                tomllib.loads((profile / "profile/agent.toml").read_text())
            )
            if cfg.endpoint != "https://" + public_host(
                Path("workspace.host").read_text()
            ):
                return 3
            return onboard.cloud_main(["run", sys.argv[2]])
        raw = sys.stdin.buffer.read(16385)
        if len(raw) > 16384:
            return 3
        data = json.loads(raw)
        if not isinstance(data, list) or len(data) != 6:
            return 3
        return connect(Path("workspace.host").read_text(), data)
    except (ValueError, OSError, TypeError, RuntimeError):
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
