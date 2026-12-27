"""Stage only the private receiver from a reviewed commit. Offline by default."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from deploy.railway import git

FILES = (
    "Dockerfile.receiver",
    "pyproject.toml",
    "uv.lock",
    "dip/__init__.py",
    "dip/adapters/__init__.py",
    "dip/adapters/accounts.py",
    "dip/config.py",
    "dip/counters.py",
    "dip/ingest.py",
    "dip/origin.py",
    "dip/portal.py",
    "dip/receiver.py",
    "dip/staging.py",
    "dip/telemetry.py",
)


GATEWAY_FILES = (
    "Dockerfile.gateway",
    "pyproject.toml",
    "uv.lock",
    "dip/__init__.py",
    "dip/analysis.py",
    "dip/gateway.py",
    "dip/demo_metrics.py",
    "dip/database_health.py",
    "dip/sessions.py",
    "dip/origin.py",
    "dip/performance.py",
    "dip/schedule.py",
    "dip/telemetry.py",
    "dip/live/index.html",
    "dip/live/live.js",
    "dip/live/live.css",
)


INGRESS_FILES = (
    "Dockerfile.ingress",
    *GATEWAY_FILES[1:],
    "dip/ingress.py",
    "dip/signing.py",
)


def stage(root: Path, revision: str, *, files: tuple[str, ...] = FILES) -> None:
    for name in files:
        if not git("ls-tree", revision, "--", name).startswith(b"100"):
            raise ValueError(f"Missing ordinary file {name}")
        target = root / ("Dockerfile" if name.startswith("Dockerfile.") else name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git("show", f"{revision}:{name}"))


def publish(root: Path, revision: str, project: UUID, environment: UUID) -> None:
    if not os.getenv("RAILWAY_TOKEN") or os.getenv("RAILWAY_API_TOKEN"):
        raise ValueError("Use only a staging-scoped project token")
    result = subprocess.run(
        [
            "railway",
            "status",
            "--json",
            "--project",
            str(project),
            "--environment",
            str(environment),
        ],
        check=True,
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    data = json.loads(result.stdout)
    if data["id"] != str(project):
        raise ValueError("Unexpected staging project")
    (target,) = [
        edge["node"]
        for edge in data["environments"]["edges"]
        if edge["node"]["id"] == str(environment) and edge["node"]["name"] == "staging"
    ]
    (service,) = [
        edge["node"]
        for edge in target["serviceInstances"]["edges"]
        if edge["node"]["serviceName"] == "dip-receiver"
    ]
    if (
        service["environmentId"] != str(environment)
        or service["numReplicas"] != 1
        or service["startCommand"]
        or service["cronSchedule"]
        or any((service["source"] or {}).values())
    ):
        raise ValueError("Expected one isolated CLI-managed staging receiver")
    domains = service["domains"]
    if domains["customDomains"] != [] or domains["serviceDomains"] != []:
        raise ValueError("Remove public domains before uploading")
    service_id = UUID(service["serviceId"])
    subprocess.run(
        [
            "railway",
            "up",
            "--ci",
            "--project",
            str(project),
            "--environment",
            str(environment),
            "--service",
            str(service_id),
            "--message",
            f"Private receiver {revision}",
        ],
        cwd=root,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--preview-gateway",
        action="store_true",
        help="Preview the separate gateway image context offline",
    )
    action.add_argument(
        "--preview-ingress",
        action="store_true",
        help="Preview the Cloudflare ingress image context offline",
    )
    action.add_argument("--apply", action="store_true")
    action.add_argument(
        "--check-store",
        action="store_true",
        help="Connect as receiver and check privileges without writing",
    )
    parser.add_argument("--commit")
    parser.add_argument("--project", type=UUID)
    parser.add_argument("--environment", type=UUID)
    args = parser.parse_args()
    if args.check_store:
        from dip.adapters.accounts import Receiver
        from dip.config import managed_store

        receiver = Receiver(managed_store("receiver"))
        try:
            receiver.verify()
        finally:
            receiver.engine.dispose()
        print("Verified managed receiver identity and tenant function permissions")
        return
    revision = git("rev-parse", "HEAD").decode().strip()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        if args.preview_gateway:
            stage(root, revision, files=GATEWAY_FILES)
            print(f"Staged gateway preview {revision}")
            return
        if args.preview_ingress:
            stage(root, revision, files=INGRESS_FILES)
            print(f"Staged ingress preview {revision}")
            return
        stage(root, revision)
        print(f"Staged private receiver {revision}")
        if args.apply:
            if not args.project or not args.environment or args.commit != revision:
                parser.error(
                    "Expected reviewed HEAD, existing staging project and environment IDs"
                )
            publish(root, revision, args.project, args.environment)
            print(
                "Upload submitted. Verify TLS and authenticated delivery before accepting."
            )


if __name__ == "__main__":
    main()
