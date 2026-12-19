"""Stage a reviewed DIP commit. Only --apply contacts an existing Railway service."""

import argparse
import hashlib
import os
import re
import secrets
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

FILES = (
    "Dockerfile.railway",
    "railway.toml",
    ".dockerignore",
    "alembic.ini",
    "pyproject.toml",
    "uv.lock",
    "dip/*.py",
    "dip/login.html",
    "migrations/*.py",
    "web/*.tsx",
    "web/package*.json",
    "web/index.html",
    "web/style.css",
)
KEY = Path(".secrets/dashboard-key")


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def stage(directory: Path, revision: str) -> None:
    entries = git("ls-tree", "-rz", revision).split(b"\0")
    for entry in entries:
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        path = Path(raw.decode())
        if (
            path == Path("web/demo.tsx")
            or path.is_relative_to("web/demo")
            or not any(fnmatchcase(str(path), pattern) for pattern in FILES)
        ):
            continue
        if not meta.startswith(b"100") or path.is_absolute() or ".." in path.parts:
            raise ValueError("Expected ordinary tracked files")
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git("show", f"{revision}:{path}"))
    for name in (
        "dip/adapters/postgres.py",
        "dip/portal.py",
        "web/main.tsx",
        "migrations/env.py",
    ):
        if not (directory / name).is_file():
            raise ValueError("Missing required dashboard source")
    image = (directory / "Dockerfile.railway").read_text()
    (directory / "Dockerfile").write_text(image)


def credential(path: Path) -> str:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as out:
            out.write(secrets.token_urlsafe(32))
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("Dashboard key must be a private file")
    key = path.read_text()
    if not re.fullmatch("[a-zA-Z0-9_-]{43}", key):
        raise ValueError("Invalid dashboard key file")
    return hashlib.sha256(key.encode()).hexdigest()


def publish(directory: Path, revision: str, project: UUID, environment: UUID) -> None:
    if not os.getenv("RAILWAY_TOKEN"):
        raise ValueError("An environment-scoped Railway project token is required")
    target = [
        "--project",
        str(project),
        "--environment",
        str(environment),
        "--service",
        "DIP",
    ]

    def cli(*args: str, stdin: str = "") -> None:
        subprocess.run(
            ["railway", *args, *target],
            input=stdin,
            text=True,
            check=True,
            cwd=directory,
        )

    cli("service", "status", "--json")
    cli(
        "variable",
        "set",
        "DIP_DASHBOARD_SHA256",
        "--stdin",
        "--skip-deploys",
        stdin=credential(KEY),
    )
    cli("up", "--ci", "--message", f"DIP {revision}")
    print(
        "Build submitted. Verify deployment, login and advancing samples before accepting release."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--commit")
    parser.add_argument("--project", type=UUID)
    parser.add_argument("--environment", type=UUID)
    args = parser.parse_args()
    revision = git("rev-parse", "HEAD").decode().strip()
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        stage(directory, revision)
        print(f"Staged DIP {revision} from tracked sources")
        if args.apply:
            if not args.project or not args.environment or args.commit != revision:
                parser.error(
                    "Supply exact reviewed HEAD, existing project and environment"
                )
            publish(directory, revision, args.project, args.environment)


if __name__ == "__main__":
    main()
