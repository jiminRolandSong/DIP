"""One-shot operator job for the partially initialized, dedicated Railway pair."""

import argparse
import os
import subprocess
import sys
from contextlib import ExitStack

import psycopg
from psycopg import sql

from dip.config import ca_file, database


def require(ok: object, reason: str) -> None:
    if not ok:
        raise SystemExit(reason)


def connect(role: str, admin: str | None = None) -> psycopg.Connection:
    url = database(role)
    if admin:
        url = url.set(username="postgres", password=os.environ[admin])
    return psycopg.connect(
        **url.translate_connect_args(username="user", database="dbname"),
        **url.query,
        gssencmode="disable",
        options="-c search_path=pg_catalog -c lock_timeout=5s -c statement_timeout=15s",
    )


def inspect_cluster(conn: psycopg.Connection, db: str, roles: list[str]) -> list[str]:
    require(conn.info.server_version // 10000 in (16, 18), "Unsupported PostgreSQL")
    require(
        conn.execute("SELECT pg_try_advisory_lock(74182361)").fetchone()[0],
        "Setup already running",
    )
    names = {
        row[0]
        for row in conn.execute(
            "SELECT datname FROM pg_database WHERE NOT datistemplate"
        )
    }
    require(names == {"postgres", "railway", db}, "Expected dedicated Railway cluster")
    require(
        not conn.execute(
            """
        SELECT 1 FROM pg_roles r WHERE rolname !~ '^pg_' AND rolname <> 'postgres'
        AND NOT (rolname = ANY(%s))
        AND NOT (current_database()='lab' AND rolname='workload'
            AND NOT (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
            AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
            AND NOT EXISTS (SELECT FROM pg_database WHERE datdba=r.oid))
    """,
            (roles,),
        ).fetchone(),
        "Unexpected cluster role",
    )
    pending = []
    for role in roles:
        row = conn.execute(
            """
            SELECT rolpassword IS NULL, rolcanlogin FROM pg_authid r
            WHERE rolname=%s AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
                OR rolreplication OR rolbypassrls)
            AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid OR roleid=r.oid)
            AND NOT EXISTS (SELECT FROM pg_database WHERE datdba=r.oid)
        """,
            (role,),
        ).fetchone()
        require(row, "Missing or privileged role: " + role)
        if row[0]:
            pending.append(role)
        else:
            require(row[1], "Existing disabled credential")
            with connect(role):
                pass  # Never overwrite a configured password.
    return pending


def grants(
    conn: psycopg.Connection, db: str, roles: list[str], pending: list[str]
) -> None:
    conn.execute(
        "REVOKE CONNECT, TEMPORARY ON DATABASE postgres, railway, template1 FROM PUBLIC"
    )
    conn.execute(
        sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(db))
    )
    conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    for role in roles:
        user = sql.Identifier(role)
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(db), user
            )
        )
        if role in pending:
            verifier = conn.pgconn.encrypt_password(
                os.environ[role.upper() + "_PASSWORD"].encode(),
                role.encode(),
                b"scram-sha-256",
            )
            conn.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                    user, sql.Literal(verifier.decode())
                )
            )
    if db == "lab":
        conn.execute("ALTER ROLE observer CONNECTION LIMIT 5")
        conn.execute("ALTER ROLE observer SET default_transaction_read_only = on")
    else:
        conn.execute("GRANT CREATE ON SCHEMA public TO migrator")
    for role in roles:
        unsafe = conn.execute(
            """
            SELECT has_database_privilege(%s,current_database(),'CREATE,TEMP')
                OR EXISTS (SELECT FROM pg_database WHERE datname <> current_database()
                    AND datallowconn AND has_database_privilege(%s,oid,'CONNECT'))
                OR EXISTS (SELECT FROM pg_namespace WHERE has_schema_privilege(%s,oid,'CREATE')
                    AND NOT (%s::text='migrator' AND nspname='public'))
        """,
            (role, role, role, role),
        ).fetchone()[0]
        require(not unsafe, "Excess privileges: " + role)


def migrate() -> None:
    keys = ("STORE_HOST", "STORE_PORT", "MIGRATOR_PASSWORD", "DIP_CA_FILE", "DIP_CLOUD")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["DIP_CA_FILE"] = ca_file()
    env["PGOPTIONS"] = "-c lock_timeout=5s -c statement_timeout=60s"
    for command in (["upgrade", "head"], ["check"]):
        subprocess.run(
            [sys.executable, "-m", "alembic", *command],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=90,
            check=True,
        )


def run(apply: bool) -> None:
    os.environ["DIP_CLOUD"] = "1"
    roles = ["observer", "runtime", "migrator"]
    secrets = [os.environ.get(role.upper() + "_PASSWORD", "") for role in roles]
    admins = [
        os.environ.get(k, "") for k in ("TARGET_ADMIN_PASSWORD", "STORE_ADMIN_PASSWORD")
    ]
    require(
        all(admins)
        and all(len(s.strip()) >= 24 for s in secrets)
        and len(set(secrets)) == 3
        and not set(secrets).intersection(admins),
        "Provide both admin references and three distinct random role passwords (24+ characters)",
    )
    with ExitStack() as stack:
        jobs = []
        for db, group, key in [
            ("lab", roles[:1], "TARGET_ADMIN_PASSWORD"),
            ("telemetry", roles[1:], "STORE_ADMIN_PASSWORD"),
        ]:
            print("Checking TLS, login and privileges:", db, flush=True)
            conn = stack.enter_context(connect(group[0], key))
            jobs.append((conn, db, group, inspect_cluster(conn, db, group)))
        for job in jobs:
            grants(*job)
        if not apply:
            for conn, *_ in jobs:
                conn.rollback()
            print("Preview passed. Changes rolled back.")
            return
        for conn, *_ in jobs:
            conn.commit()
        print("Checking role connections and migrating telemetry", flush=True)
        with connect("observer") as observer:
            require(
                observer.execute("SHOW transaction_read_only").fetchone() == ("on",),
                "Observer is writable",
            )
            observer.execute(
                "SELECT xact_commit FROM pg_stat_database WHERE datname=current_database()"
            ).fetchone()
        migrate()
        with connect("runtime") as runtime:
            runtime.execute("SELECT 1 FROM public.sample LIMIT 1")
        print("DIP setup complete. Verify API readiness after deployment.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    try:
        run(parser.parse_args().apply)
    except Exception as exc:  # noqa: BLE001 - redact all driver errors at CLI boundary
        sys.exit(
            "Setup stopped: "
            + type(exc).__name__
            + ". Check TLS trust, host names, credentials and schema. No automatic rollback across clusters."
        )
