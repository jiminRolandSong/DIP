"""Preview the hosted demo images offline. Never contacts Railway or a database."""

import argparse
import base64
import hashlib
import hmac
import secrets
import sys
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory

from deploy.railway import git
from deploy.receiver import stage

PYTHON = ("pyproject.toml", "uv.lock", "dip/__init__.py")
IMAGES = {
    "target": (
        "Dockerfile.target",
        "deploy/preflight.sql",
        "deploy/statements.sql",
        "deploy/target/init.sh",
        "deploy/target/pg_hba.conf",
        "deploy/target/start.sh",
        "deploy/target/target.sql",
    ),
    "workload": (
        "Dockerfile.workload",
        *PYTHON,
        "dip/schedule.py",
        "workload/__init__.py",
        "workload/run.py",
        "workload/tx.sql",
    ),
    "agent": (
        "Dockerfile.hosted",
        *PYTHON,
        "dip/adapters/__init__.py",
        "dip/adapters/base.py",
        "dip/adapters/mysql.py",
        "dip/adapters/postgres.py",
        "dip/agent.py",
        "dip/config.py",
        "dip/counters.py",
        "dip/hosted.py",
        "dip/disk.py",
        "dip/origin.py",
        "dip/remote.py",
        "dip/spool.py",
        "dip/telemetry.py",
    ),
    "cleanup": ("Dockerfile.cleanup", *PYTHON, "dip/cleanup.py", "dip/config.py"),
}
SERVICES = {
    "target": "dip-demo-target",
    "workload": "dip-workload",
    "agent": "dip-agent",
    "cleanup": "dip-cleanup",
}
# Names only. Values belong in the service, never in a file or a terminal log.
VARIABLES = {
    "target": (
        "DIP_DEMO_ID",
        "DIP_OBSERVER_VERIFIER",
        "DIP_WORKLOAD_VERIFIER",
        "DIP_TARGET_CERT_PEM",
        "DIP_TARGET_KEY_PEM",
        "DIP_OBSERVER_STATS",
    ),
    "workload": (
        "DIP_WORKLOAD_ENABLED",
        "DIP_DEMO_ID",
        "TARGET_HOST",
        "WORKLOAD_PASSWORD",
        "DIP_TARGET_CA_PEM",
        "DIP_SCHEDULE",
        "DIP_WORKLOAD_MAX_TPS",
        "DIP_WORKLOAD_MAX_MB",
        "DIP_WORKLOAD_MAX_HOURS",
        "DIP_WORKLOAD_UNTIL",
        "DIP_WORKLOAD_SEED",
    ),
    "agent": (
        "DIP_ENDPOINT",
        "DIP_AGENT_TOKEN",
        "TARGET_HOST",
        "OBSERVER_PASSWORD",
        "DIP_TARGET_CA_PEM",
        "RAILWAY_RUN_UID",
    ),
    "cleanup": (
        "DIP_CLOUD",
        "DIP_STORE_PROFILE",
        "DIP_SUPABASE_REF",
        "STORE_HOST",
        "DIP_CA_PEM",
        "DIP_DEMO_CLEANUP_PASSWORD",
    ),
}


def scram(password: str, salt: bytes, rounds: int) -> tuple[bytes, bytes]:
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    client = hmac.digest(salted, b"Client Key", "sha256")
    return hashlib.sha256(client).digest(), hmac.digest(salted, b"Server Key", "sha256")


def verifier(password: str) -> str:
    """RFC 5803 value for CREATE ROLE. The target never sees the password."""
    if len(password) < 32 or not password.isascii() or not password.isprintable():
        raise ValueError("Use at least 32 printable ASCII characters")
    salt = secrets.token_bytes(16)
    b64 = [base64.b64encode(v).decode() for v in (salt, *scram(password, salt, 4096))]
    return f"SCRAM-SHA-256$4096:{b64[0]}${b64[1]}:{b64[2]}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", choices=[*IMAGES, "verifier"], nargs="?")
    args = parser.parse_args()
    if args.image == "verifier":
        value = getpass() if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
        print(verifier(value))
        return
    revision = git("rev-parse", "HEAD").decode().strip()
    for name in [args.image] if args.image else IMAGES:
        with TemporaryDirectory() as tmp:
            stage(Path(tmp), revision, files=IMAGES[name])
            size = sum(p.stat().st_size for p in Path(tmp).rglob("*") if p.is_file())
        print(f"{SERVICES[name]} {revision[:12]} {len(IMAGES[name])} files {size} B")
        print("  " + " ".join(VARIABLES[name]))


if __name__ == "__main__":
    main()
