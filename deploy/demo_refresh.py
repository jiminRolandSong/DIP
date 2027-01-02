"""DIP: create new secrets for the public demo on this computer and store them in Railway.

Run from the root of the DIP checkout, signed in to the Railway CLI:

    git fetch origin main
    uv run --no-project --with cryptography==51.0.1 python demo_refresh.py COMMIT            # preview
    uv run --no-project --with cryptography==51.0.1 python demo_refresh.py COMMIT --apply

Sets secrets on dip-demo-target, dip-workload, dip-agent and dip-cleanup in the
staging project without restarting them, and uploads only the dip-cleanup image.
Secrets go to Railway over stdin. They are never printed, passed as arguments or
written to disk. Shown are the certificate dates, the SHA-256 fingerprint of the
Agent token and the SCRAM verifier of the cleanup login. None of them is a secret
that can be used to sign in.
"""

import argparse
import hashlib
import io
import json
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = "741e6515-5908-44f1-a230-f96d03887da2"  # dip-staging
ENVIRONMENT = "2275f202-6bd9-47ad-9cb1-a81f4c7b1c91"  # staging
HOST = "dip-demo-target.railway.internal"
CERT_DAYS = 365


def certificate() -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    now = datetime.now(UTC)
    public = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=CERT_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False
        )
        .add_extension(public, critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(public),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    return (
        cert.public_bytes(pem).decode(),
        key.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode(),
    )


def expires(pem: str) -> str:
    from cryptography import x509

    return min(
        cert.not_valid_after_utc
        for cert in x509.load_pem_x509_certificates(pem.encode())
    ).isoformat()


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", *args])


def where(service: str) -> list[str]:
    return ["--project", PROJECT, "--environment", ENVIRONMENT, "--service", service]


def put(cli: str, service: str, name: str, value: str) -> None:
    """Send one value over stdin. Output is hidden because it could echo the value."""
    done = subprocess.run(
        [cli, "variable", "set", name, "--stdin", "--skip-deploys", *where(service)],
        input=value.encode(),
        capture_output=True,
        check=False,
    )
    if done.returncode:
        raise SystemExit(
            f"Railway refused {service} {name}. Nothing secret was printed."
        )
    print(f"  set {service} {name}", flush=True)


def receiver_expiry(cli: str) -> str:
    """Read one public certificate. The other values stay in this process."""
    done = subprocess.run(
        [cli, "variable", "list", "--json", *where("dip-receiver")],
        capture_output=True,
        check=False,
    )
    try:
        return expires(json.loads(done.stdout)["DIP_RECEIVER_CERT_PEM"])
    except (ValueError, KeyError, TypeError):
        return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("commit")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.commit):
        raise SystemExit("Pass the full commit that Claude sent")
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", args.commit, "origin/main"],
        capture_output=True,
        check=False,
    ).returncode:
        raise SystemExit("That commit is not on main. Run: git fetch origin main")
    cli = shutil.which("railway")
    if not cli:
        raise SystemExit("Install the Railway CLI and run: railway login")
    with TemporaryDirectory(ignore_cleanup_errors=True) as source:
        with tarfile.open(
            fileobj=io.BytesIO(git("archive", args.commit, "deploy"))
        ) as tar:
            tar.extractall(source, filter="data")
        sys.path.insert(0, source)
        sys.dont_write_bytecode = True
        from deploy import hosted

        if not Path(hosted.__file__).resolve().is_relative_to(Path(source).resolve()):
            raise SystemExit("Loaded the wrong deploy package")
        run(cli, hosted, args.commit, args.apply)


def run(cli: str, hosted, commit: str, apply: bool) -> None:
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        hosted.stage(Path(tmp), commit, files=hosted.IMAGES["cleanup"])
        observer, workload, cleanup = (secrets.token_hex(32) for _ in range(3))
        token = secrets.token_urlsafe(32)
        demo = "dipdemo-" + secrets.token_hex(8)
        cert, key = certificate()
        values = {
            "dip-demo-target": {
                "DIP_DEMO_ID": demo,
                "DIP_OBSERVER_VERIFIER": hosted.verifier(observer),
                "DIP_WORKLOAD_VERIFIER": hosted.verifier(workload),
                "DIP_TARGET_CERT_PEM": cert,
                "DIP_TARGET_KEY_PEM": key,
            },
            "dip-workload": {
                "DIP_DEMO_ID": demo,
                "WORKLOAD_PASSWORD": workload,
                "DIP_TARGET_CA_PEM": cert,
            },
            "dip-agent": {
                "DIP_AGENT_TOKEN": token,
                "OBSERVER_PASSWORD": observer,
                "DIP_TARGET_CA_PEM": cert,
            },
            "dip-cleanup": {"DIP_DEMO_CLEANUP_PASSWORD": cleanup},
        }
        print(f"Commit {commit[:12]}, Railway project dip-staging, environment staging")
        if not apply:
            for service, items in values.items():
                print(f"  would set {service}: {', '.join(items)}")
            print("  would upload dip-cleanup")
            print("Preview only. Nothing was changed.")
            return
        if subprocess.run([cli, "whoami"], capture_output=True, check=False).returncode:
            raise SystemExit("Sign in first: railway login")
        print("Setting variables without restarting a service", flush=True)
        for service, items in values.items():
            for name, value in items.items():
                put(cli, service, name, value)
        print("Uploading dip-cleanup", flush=True)
        uploaded = subprocess.run(
            [
                cli,
                "up",
                "--ci",
                *where("dip-cleanup"),
                "--message",
                f"Cleanup {commit[:12]}",
            ],
            cwd=tmp,
            check=False,
        ).returncode
    print(f"\nUpload exit code: {uploaded}")
    print(f"Target certificate ends:   {expires(cert)}")
    print(f"Receiver certificate ends: {receiver_expiry(cli)}")
    print(f"Agent token fingerprint:   {hashlib.sha256(token.encode()).hexdigest()}")
    print(f"Cleanup login verifier:    {hosted.verifier(cleanup)}")
    print("Done. Claude continues with the registration.")


if __name__ == "__main__":
    main()
