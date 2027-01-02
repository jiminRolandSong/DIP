"""Run the private images against a disposable managed store. Nothing external.

Covers the operator console, both verified TLS hops, signup, tenant isolation and
revocation. The public tunnel, real pooler and provider routing are out of scope.
DIP_LAB_RUN_ARGS adds docker run arguments on hosts without container IPv6.
"""

import hashlib
import json
import os
import shlex
import ssl
import subprocess
import sys
from pathlib import Path

import psycopg
import sqlalchemy as sa

from deploy import private_setup
from deploy.private_plan import render
from deploy.supabase import migrate

root, port, name = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
REF = "a" * 20
PROBE = Path("lab/private_probe.py")


def connect(role: str, password: str) -> psycopg.Connection:
    return psycopg.connect(
        host="localhost",
        port=port,
        dbname="postgres",
        user=role,
        password=password,
        sslmode="verify-full",
        sslrootcert=str(root / "server.crt"),
        autocommit=True,
    )


def start(service: str, suffix: str, image: str, settings: dict) -> None:
    env = settings | {
        "RAILWAY_ENVIRONMENT_NAME": "staging",
        "RAILWAY_SERVICE_NAME": service,
        "RAILWAY_PRIVATE_DOMAIN": service + ".railway.internal",
    }
    subprocess.run(
        [
            *("docker", "run", "-d", "--name", f"{name}-{suffix}"),
            *("--network", f"{name}-net", "--network-alias"),
            f"{service}.railway.internal",
            *("--read-only", "--tmpfs", "/tmp:mode=1777", "--cap-drop", "ALL"),
            *(arg for key in env for arg in ("-e", key)),
            *shlex.split(os.getenv("DIP_LAB_RUN_ARGS", "")),
            image,
        ],
        env=os.environ | env,
        stdout=subprocess.DEVNULL,
        check=True,
    )


def probe(stage: str, **values: str) -> dict:
    """Act as the edge: the only client that trusts the Workspace CA."""
    done = subprocess.run(
        [
            *("docker", "run", "-i", "--rm", "--network", f"{name}-net"),
            *("-e", "INPUT", "dip-workspace-check", "python", "-"),
        ],
        env=os.environ | {"INPUT": json.dumps(values | {"stage": stage})},
        input=PROBE.read_text(),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        for suffix in ("api", "web"):
            subprocess.run(
                ["docker", "logs", "--tail", "15", f"{name}-{suffix}"], check=False
            )
        raise SystemExit(f"Probe {stage} failed\n{done.stderr[-1500:]}")
    return json.loads(done.stdout)


def login_state(admin: psycopg.Connection) -> dict:
    return dict(
        admin.execute(
            "SELECT rolname,rolcanlogin FROM pg_roles WHERE rolname=ANY(%s)",
            (list(private_setup.ROLES),),
        ).fetchall()
    )


url = sa.URL.create(
    "postgresql+psycopg",
    username="migrator",
    password=(root / "migrator").read_text(),
    host="localhost",
    port=int(port),
    database="postgres",
    query={"sslmode": "verify-full", "sslrootcert": str(root / "server.crt")},
)
engine = sa.create_engine(url, hide_parameters=True, poolclass=sa.NullPool)
with engine.begin() as conn:
    assert migrate(conn, True) == "Applied t007"

with connect("postgres", (root / "postgres").read_text()) as admin:
    for role in private_setup.ROLES:
        private_setup.lock(admin, role)
    assert not private_setup.inspect(admin)
    try:
        private_setup.invite(admin, connect)
    except ValueError:
        pass
    else:
        raise AssertionError("Invitation issued before the overlay")
    assert private_setup.overlay(admin, connect)
    assert not private_setup.overlay(admin, connect)
    assert not any(login_state(admin).values())
    passwords = {
        role: private_setup.unlock(admin, role) for role in ("receiver", "workspace")
    }
    for role, password in passwords.items():
        with connect(role, password) as conn:
            try:
                conn.execute("SELECT * FROM tenancy.invitation")
            except psycopg.errors.InsufficientPrivilege:
                pass
            else:
                raise AssertionError("Service login reads tenant tables")

    plan = render(json.loads(Path("deploy/private/example.json").read_text()))
    sealed = private_setup.bundle(
        passwords, (root / "server.crt").read_text(), "t" * 60
    )
    for service, suffix, image in (
        ("dip-receiver", "api", "dip-receiver-check"),
        ("dip-workspace", "web", "dip-workspace-check"),
    ):
        # The lab has no pooler username mapping. Everything else is as reviewed.
        settings = plan[service]["settings"] | {
            "DIP_STORE_PROFILE": "supabase-direct",
            "STORE_HOST": f"db.{REF}.supabase.co",
        }
        start(service, suffix, image, settings | sealed[service])
    trust = {
        "workspace_ca": sealed["dip-tunnel"]["DIP_WORKSPACE_CA_PEM"],
        "receiver_ca": sealed["dip-workspace"]["DIP_RECEIVER_CA_PEM"],
    }
    ssl.create_default_context(cadata=trust["workspace_ca"])
    probe("closed", **trust)

    first = private_setup.invite(admin, connect)
    code = private_setup.invite(admin, connect)
    assert not login_state(admin)["migrator"]
    owner = probe("owner", code=code, stale=first, **trust)
    second = private_setup.invite(admin, connect)
    probe("tenant", code=second, source=owner["source"], **trust)
    probe("revoke", **owner, **trust)

    for role in private_setup.ROLES:
        private_setup.lock(admin, role)
    assert not any(login_state(admin).values())

logs = "".join(
    subprocess.run(
        ["docker", "logs", f"{name}-{suffix}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for suffix in ("api", "web")
)
for value in (*passwords.values(), code, owner["token"], owner["password"]):
    assert value not in logs
    assert hashlib.sha256(value.encode()).hexdigest() not in logs
print("Verified private images, both TLS hops, signup, tenant isolation and revocation")
