"""Operator console for the private store and service secrets. Run on a trusted PC.

Secrets are prompted without echo, generated in memory and sent over verified TLS
or to the Railway CLI through stdin. They are never printed, except the one-time
owner code of the invite command, and never written to a file or an argument.
"""

import argparse
import hashlib
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg import sql

from deploy.hosted import verifier
from dip.cloud_workspace import check_store_assignment

ROOT = Path(__file__).parent
SERVICES = ("receiver", "workspace")
ROLES = ("migrator", *SERVICES, "dip_maintenance")
PROJECT = "dip-private"
# Everything the console publishes. True marks what must never be readable again.
PUBLISHED = {
    "dip-receiver": {
        "RECEIVER_PASSWORD": True,
        "DIP_CA_PEM": False,
        "DIP_RECEIVER_CERT_PEM": False,
        "DIP_RECEIVER_KEY_PEM": True,
        "STORE_HOST": False,
    },
    "dip-workspace": {
        "WORKSPACE_PASSWORD": True,
        "DIP_CA_PEM": False,
        "DIP_WORKSPACE_CERT_PEM": False,
        "DIP_WORKSPACE_KEY_PEM": True,
        "DIP_RECEIVER_CA_PEM": False,
        "STORE_HOST": False,
    },
    "dip-tunnel": {"TUNNEL_TOKEN": True, "DIP_WORKSPACE_CA_PEM": False},
}
Connect = Callable[[str, str], psycopg.Connection]


def render(text: str, values: dict[str, str]) -> str:
    """Expand the few psql directives in our reviewed files. Refuse any other."""
    result = []
    branch = None
    for line in text.splitlines():
        if line == "\\if :{?managed_workspace}" and branch is None:
            branch = True
        elif line == "\\else" and branch is not None:
            branch = False
        elif line == "\\endif" and branch is not None:
            branch = None
        elif line == "\\set ON_ERROR_STOP on":
            continue
        elif match := re.fullmatch(r"  \\set (expected_db) (postgres|telemetry)", line):
            if branch:
                values = values | {match[1]: match[2]}
        elif line.lstrip().startswith("\\"):
            raise ValueError("Unexpected psql directive")
        elif branch is not False:
            result.append(line)
    if branch is not None or any(
        not re.fullmatch("[a-z0-9_]+", value) for value in values.values()
    ):
        raise ValueError("Invalid SQL input")
    body = re.sub(r":'(\w+)'", lambda m: f"'{values[m[1]]}'", "\n".join(result))
    return body + "\n"


def managed(ref: str, host: str, ca: Path) -> Connect:
    if not re.fullmatch("[a-z0-9]{20}", ref) or not re.fullmatch(
        r"aws-[0-9]+-ap-northeast-2\.pooler\.supabase\.com", host
    ):
        raise ValueError("Expected the private project and the Seoul session pooler")

    def connect(role: str, password: str) -> psycopg.Connection:
        return psycopg.connect(
            host=host,
            port=5432,
            dbname="postgres",
            user=f"{role}.{ref}",
            password=password,
            sslmode="verify-full",
            sslrootcert=str(ca),
            gssencmode="disable",
            connect_timeout=10,
            autocommit=True,
            prepare_threshold=None,
        )

    return connect


def locate(ref: str, ca: Path, password: str) -> tuple[str, Connect]:
    """Find the project's Seoul session pooler. TLS is verified before login."""
    for host in (f"aws-{n}-ap-northeast-2.pooler.supabase.com" for n in range(3)):
        connect = managed(ref, host, ca)
        try:
            connect("postgres", password).close()
        except psycopg.OperationalError as error:
            # Only a pooler that does not know the project justifies another try.
            if "not found" in str(error).lower() or "resolve" in str(error).lower():
                continue
            raise
        return host, connect
    raise ValueError("No Seoul session pooler knows this project")


def inspect(admin: psycopg.Connection) -> bool:
    """Return whether the invitation overlay exists. Refuse an unexpected store."""
    row = admin.execute(
        """
        SELECT current_user='postgres' AND current_database()='postgres'
          AND (SELECT nspowner='migrator'::regrole FROM pg_namespace WHERE nspname='tenancy')
          AND to_regprocedure('tenancy.remote_push(text,boolean,jsonb)') IS NOT NULL
          AND to_regprocedure('tenancy.prune(integer)') IS NOT NULL
          AND NOT EXISTS (SELECT FROM pg_class WHERE relname='demo_scope'
            AND relnamespace=to_regnamespace('tenancy'))
          AND count(*)=4 AND bool_and(NOT (rolsuper OR rolcreatedb OR rolcreaterole
            OR rolreplication OR rolbypassrls
            OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid))),
          EXISTS (SELECT FROM pg_class WHERE relname='invitation'
            AND relnamespace=to_regnamespace('tenancy'))
        FROM pg_roles WHERE rolname = ANY(%s)
        """,
        (list(ROLES),),
    ).fetchone()
    if not row or row[0] is not True:
        raise ValueError("Unexpected store, roles or administrator")
    return row[1]


def unlock(admin: psycopg.Connection, role: str) -> str:
    """Set a fresh password. The server receives only its SCRAM verifier."""
    password = secrets.token_urlsafe(48)
    admin.execute(
        sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier(role), sql.Literal(verifier(password))
        )
    )
    return password


def active(admin: psycopg.Connection) -> bool:
    """Service logins open only as the last step, so they mark a live deployment."""
    row = admin.execute(
        "SELECT bool_or(rolcanlogin) FROM pg_roles WHERE rolname = ANY(%s)",
        (list(SERVICES),),
    ).fetchone()
    return not row or row[0] is not False


def activate(admin: psycopg.Connection, passwords: dict[str, str]) -> None:
    """Switch both service logins together, or neither."""
    with admin.transaction():
        for role in SERVICES:
            admin.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(verifier(passwords[role]))
                )
            )


def lock(admin: psycopg.Connection, role: str) -> None:
    admin.execute(
        sql.SQL("ALTER ROLE {} NOLOGIN PASSWORD NULL").format(sql.Identifier(role))
    )


def reach(connect: Connect, role: str, password: str) -> psycopg.Connection:
    """A pooler can serve a stale credential for a moment after a change."""
    for attempt in range(6):
        try:
            return connect(role, password)
        except psycopg.OperationalError:
            if attempt == 5:
                raise
            time.sleep(5)
    raise AssertionError


@contextmanager
def migrator(admin: psycopg.Connection, connect: Connect):
    """Open the schema owner briefly and always lock it again."""
    try:
        with reach(connect, "migrator", unlock(admin, "migrator")) as conn:
            yield conn
    finally:
        lock(admin, "migrator")


def overlay(admin: psycopg.Connection, connect: Connect) -> bool:
    """Apply personal.sql once, with a bootstrap code that nobody knows."""
    if inspect(admin):
        return False
    digest = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
    with migrator(admin, connect) as conn:
        conn.execute(
            render(
                (ROOT / "personal.sql").read_text(encoding="utf-8"),
                {"bootstrap": digest},
            ).encode()
        )
    return True


def invite(admin: psycopg.Connection, connect: Connect) -> str:
    if not inspect(admin):
        raise ValueError("Apply the store overlay first")
    code = secrets.token_urlsafe(32)
    digest = hashlib.sha256(code.encode()).hexdigest()
    with migrator(admin, connect) as conn:
        conn.execute(
            render(
                (ROOT / "invite.sql").read_text(encoding="utf-8"), {"owner": digest}
            ).encode()
        )
    return code


def certificate(host: str) -> tuple[str, str, str]:
    """One throwaway CA per listener. Its private key is never kept."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    now = datetime.now(UTC)

    def build(subject: str, key, issuer: str, signer, *extensions) -> x509.Certificate:
        builder = (
            x509.CertificateBuilder()
            .subject_name(
                x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, subject)])
            )
            .issuer_name(
                x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, issuer)])
            )
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(hours=1))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
                False,
            )
        )
        for extension, critical in extensions:
            builder = builder.add_extension(extension, critical)
        return builder.sign(signer, hashes.SHA256())

    def usage(ca: bool) -> x509.KeyUsage:
        return x509.KeyUsage(not ca, False, False, False, False, ca, ca, False, False)

    root, leaf = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    name = "DIP private " + host.split(".")[0]
    ca = build(
        name,
        root,
        name,
        root,
        (x509.BasicConstraints(ca=True, path_length=0), True),
        (usage(True), True),
    )
    cert = build(
        host,
        leaf,
        name,
        root,
        (x509.BasicConstraints(ca=False, path_length=None), True),
        (usage(False), True),
        (x509.SubjectAlternativeName([x509.DNSName(host)]), False),
        (x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False),
    )
    pem = serialization.Encoding.PEM
    return (
        ca.public_bytes(pem).decode(),
        cert.public_bytes(pem).decode(),
        leaf.private_bytes(
            pem,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode(),
    )


def bundle(passwords: dict[str, str], store_ca: str, token: str) -> dict:
    """Exactly the sealed_inputs of private_plan for each service."""
    receiver = certificate("dip-receiver.railway.internal")
    workspace = certificate("dip-workspace.railway.internal")
    return {
        "dip-receiver": {
            "RECEIVER_PASSWORD": passwords["receiver"],
            "DIP_CA_PEM": store_ca,
            "DIP_RECEIVER_CERT_PEM": receiver[1],
            "DIP_RECEIVER_KEY_PEM": receiver[2],
        },
        "dip-workspace": {
            "WORKSPACE_PASSWORD": passwords["workspace"],
            "DIP_CA_PEM": store_ca,
            "DIP_WORKSPACE_CERT_PEM": workspace[1],
            "DIP_WORKSPACE_KEY_PEM": workspace[2],
            "DIP_RECEIVER_CA_PEM": receiver[0],
        },
        "dip-tunnel": {"TUNNEL_TOKEN": token, "DIP_WORKSPACE_CA_PEM": workspace[0]},
    }


def railway(project: UUID) -> Callable:
    """Use the operator's signed-in CLI. Values travel through stdin only."""
    command = shutil.which("railway")
    if not command:
        raise ValueError("Install and sign in to the Railway CLI first")
    target = ["--project", str(project), "--environment", "staging"]

    def run(*args: str, service: str | None = None, value: str | None = None) -> str:
        scope = ["--service", service] if service else []
        done = subprocess.run(
            [command, *args, *target, *scope],
            input=value,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        if done.returncode:
            # The CLI's own output could repeat an input. Name the step only.
            step = " ".join(args[:3]) + (f" for {service}" if service else "")
            raise ValueError(f"Railway CLI refused {step}")
        return done.stdout

    return run


def load(text: str) -> dict:
    """Parse CLI output. Never let a parser error quote it."""
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if type(value) is not dict:
        raise ValueError("Unexpected Railway CLI output. Update the CLI")
    return value


def variables(run: Callable, service: str) -> dict:
    """Current variables. Sealed ones are None. Callers must not print values."""
    return load(run("variable", "list", "--json", service=service))


def identify(run: Callable, project: UUID, ref: str, demo: str) -> None:
    """Refuse any Railway project or store except the assigned private pair.

    The project is recognized by what Railway reports, not by the given UUID
    alone. Its services must already be assigned to the given store.
    """
    status = load(run("status", "--json"))
    try:
        services = [edge["node"]["name"] for edge in status["services"]["edges"]]
        scope = [edge["node"]["name"] for edge in status["environments"]["edges"]]
        found = status["id"], status["name"], scope, sorted(services)
    except (KeyError, TypeError):
        found = None
    if found != (str(project), PROJECT, ["staging"], sorted(PUBLISHED)):
        raise ValueError("This is not the dedicated dip-private Railway project")
    workspace, receiver = (variables(run, f"dip-{role}") for role in SERVICES[::-1])
    check_store_assignment(ref, demo, str(workspace.get("DIP_SUPABASE_REF")))
    if (
        workspace.get("DIP_PRIVATE_STORE_REF") != ref
        or workspace.get("DIP_DEMO_STORE_REF") != demo
        or receiver.get("DIP_SUPABASE_REF") != ref
    ):
        raise ValueError("Private store assignment mismatch")


def audit(run: Callable) -> dict:
    """Names only. Report what is published and which secrets are not sealed."""
    report = {"missing": [], "unsealed": []}
    for service, names in PUBLISHED.items():
        current = variables(run, service)
        for name, sensitive in names.items():
            if name not in current:
                report["missing"].append(f"{service} {name}")
            elif sensitive and current[name] is not None:
                report["unsealed"].append(f"{service} {name}")
    return report


def publish(run: Callable, values_by_service: dict) -> None:
    for service, values in values_by_service.items():
        for name, value in values.items():
            run(
                "variable",
                "set",
                name,
                "--stdin",
                "--skip-deploys",
                service=service,
                value=value,
            )
            print(f"Set {service} {name}")


def provision(
    admin: psycopg.Connection,
    connect: Connect,
    run: Callable,
    *,
    host: str,
    store_ca: str,
    token: str,
    rotate: bool = False,
) -> None:
    """Publish every setting first and switch the database logins last.

    Nothing is deployed and running containers keep their settings, so a failure
    before the switch leaves them working with the old passwords.
    """
    if not rotate and (active(admin) or not audit(run)["missing"]):
        raise ValueError(
            "This deployment already has credentials. apply never replaces them"
        )
    if rotate and not inspect(admin):
        raise ValueError("Nothing to rotate. Use apply first")
    print("Overlay applied" if overlay(admin, connect) else "Overlay kept")
    passwords = {role: secrets.token_urlsafe(48) for role in SERVICES}
    services = bundle(passwords, store_ca, token)
    for role in SERVICES:
        services[f"dip-{role}"]["STORE_HOST"] = host
    try:
        publish(run, services)
    except BaseException:
        print(
            "Publishing stopped part way. Database logins were not changed and "
            "running services keep working. Do not redeploy. Run the same "
            "command again until it finishes."
        )
        raise
    try:
        activate(admin, passwords)
        for role, password in passwords.items():
            reach(connect, role, password).close()
    except BaseException:
        print(
            "All settings are published but the new logins are not confirmed. "
            "Do not redeploy. Run check, then rotate."
        )
        raise


def verify_ca(path: Path) -> str:
    pem = path.read_text(encoding="ascii")
    if "PRIVATE KEY" in pem or "-----BEGIN CERTIFICATE-----" not in pem:
        raise ValueError("Expected the public Supabase CA certificate")
    return pem


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("audit", "check", "apply", "rotate", "invite", "lock")
    )
    parser.add_argument("--ref", required=True, help="private Supabase project")
    parser.add_argument("--demo-ref", required=True, help="excluded demo project")
    parser.add_argument(
        "--project", type=UUID, required=True, help="private Railway project"
    )
    parser.add_argument("--pooler", help="Seoul session pooler host, else detected")
    parser.add_argument("--ca", type=Path, help="Supabase CA file")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        sys.exit("Run this in an interactive terminal")
    try:
        run = railway(args.project)
        identify(run, args.project, args.ref, args.demo_ref)
        if args.action == "audit":
            report = audit(run)
            print(json.dumps(report, indent=2))
            if any(report.values()):
                sys.exit("Not ready. Names above are missing or not sealed")
            return
        if not args.ca:
            raise ValueError("Supply the Supabase CA file")
        store_ca = verify_ca(args.ca)
        if args.action == "rotate":
            print(
                "This replaces both service passwords and all certificates. New "
                "database connections fail until all three services are redeployed."
            )
            if input(f"Type 'rotate {PROJECT}' to continue: ") != f"rotate {PROJECT}":
                raise ValueError("Not confirmed")
        token = ""
        if args.action in ("apply", "rotate"):
            token = getpass("Tunnel token (hidden): ").strip()
            if not re.fullmatch(r"[A-Za-z0-9+/_=-]{40,1024}", token):
                raise ValueError("Unexpected tunnel token")
        password = getpass("Supabase database password (hidden): ")
        if args.pooler:
            host, connect = args.pooler, managed(args.ref, args.pooler, args.ca)
        else:
            host, connect = locate(args.ref, args.ca, password)
        print(f"Session pooler {host}")
        with connect("postgres", password) as admin:
            ready = inspect(admin)
            if args.action == "check":
                state = {"overlay": ready, "service_logins": active(admin)}
                print(json.dumps({"store": "expected"} | state | audit(run)))
            elif args.action == "lock":
                for role in ROLES:
                    lock(admin, role)
                print("Locked all four roles")
            elif args.action == "invite":
                print("Single-use owner code, valid for 24 hours. Keep it private:")
                print(invite(admin, connect))
            else:
                provision(
                    admin,
                    connect,
                    run,
                    host=host,
                    store_ca=store_ca,
                    token=token,
                    rotate=args.action == "rotate",
                )
                print("Done. Nothing was deployed.")
    except (ValueError, OSError) as error:
        sys.exit(f"Stopped. {error}")
    except psycopg.Error as error:
        sys.exit(f"Stopped. Database error {error.sqlstate or 'connection'}")
    except KeyboardInterrupt:
        sys.exit("Stopped by the operator")


if __name__ == "__main__":
    main()
