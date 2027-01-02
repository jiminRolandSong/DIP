"""Encrypted backup of the private store and a restore rehearsal. Trusted PC only.

The store is only read. Every backup is decrypted again and restored into a
throwaway PostgreSQL container without network, then compared with the source.
Needs Docker. Secrets are prompted and reach containers through stdin.
"""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path

import psycopg
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from deploy.private_setup import inspect, locate, managed, verify_ca
from dip.cloud_workspace import check_store_assignment

IMAGE = "postgres:17-bookworm"
MAGIC = b"DIP-BACKUP-1\n"
LIMIT = 600 * 1024 * 1024
OWNERS = ("migrator", "workspace", "receiver", "dip_maintenance")
# Roles a managed project may name in grants. All without login in the rehearsal.
OTHERS = ("postgres", "anon", "authenticated", "service_role")

# Structure, rights and definitions. Grantors are left out: a restore renames them.
SHAPE = """
SELECT 'table', c.relname, pg_get_userbyid(c.relowner), c.relrowsecurity::text
  FROM pg_class c WHERE c.relnamespace='tenancy'::regnamespace AND c.relkind='r'
UNION ALL SELECT 'column', c.relname, a.attname,
    format_type(a.atttypid,a.atttypmod)||a.attnotnull
    ||coalesce(pg_get_expr(d.adbin,d.adrelid),'')
  FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
  LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
  WHERE c.relnamespace='tenancy'::regnamespace AND c.relkind='r'
    AND a.attnum>0 AND NOT a.attisdropped
UNION ALL SELECT 'constraint', conrelid::regclass::text, conname, pg_get_constraintdef(oid)
  FROM pg_constraint WHERE connamespace='tenancy'::regnamespace
UNION ALL SELECT 'index', tablename, indexname, indexdef
  FROM pg_indexes WHERE schemaname='tenancy'
UNION ALL SELECT 'trigger', tgrelid::regclass::text, tgname, pg_get_triggerdef(t.oid)
  FROM pg_trigger t JOIN pg_class c ON c.oid=tgrelid
  WHERE c.relnamespace='tenancy'::regnamespace AND NOT tgisinternal
UNION ALL SELECT 'function', p.oid::regprocedure::text, pg_get_userbyid(p.proowner),
    md5(pg_get_functiondef(p.oid))
  FROM pg_proc p WHERE p.pronamespace='tenancy'::regnamespace
UNION ALL SELECT 'grant', o.name, coalesce(r.rolname,'PUBLIC'), x.privilege_type||x.is_grantable
  FROM (
    SELECT relname::text, coalesce(relacl,acldefault('r',relowner)) FROM pg_class
      WHERE relnamespace='tenancy'::regnamespace AND relkind='r'
    UNION ALL SELECT oid::regprocedure::text, coalesce(proacl,acldefault('f',proowner))
      FROM pg_proc WHERE pronamespace='tenancy'::regnamespace
    UNION ALL SELECT 'schema', coalesce(nspacl,acldefault('n',nspowner))
      FROM pg_namespace WHERE nspname='tenancy'
  ) o(name,acl) CROSS JOIN LATERAL aclexplode(o.acl) x
  LEFT JOIN pg_roles r ON r.oid=x.grantee
"""
TABLES = """SELECT relname FROM pg_class
 WHERE relnamespace='tenancy'::regnamespace AND relkind='r' ORDER BY 1"""


def digest(name: str) -> str:
    """Row count and an order-free checksum of one table."""
    if not re.fullmatch("[a-z_]+", name):
        raise ValueError("Unexpected table name")
    return f"""SELECT count(*)||':'||coalesce(
      sum(('x'||left(md5(t::text),15))::bit(60)::bigint),0) FROM tenancy.{name} t"""


def describe(query) -> dict:
    """Comparable fingerprint. query runs SQL and returns rows of text."""
    shape = sorted("|".join(map(str, row)) for row in query(SHAPE))
    return {
        "shape": shape,
        "data": {name: query(digest(name))[0][0] for (name,) in query(TABLES)},
    }


def docker() -> str:
    command = shutil.which("docker")
    if (
        not command
        or subprocess.run(
            [command, "info"], capture_output=True, check=False
        ).returncode
    ):
        raise ValueError("Start Docker Desktop first")
    return command


def prepare() -> None:
    """Fetch the image before anything is prompted or a snapshot is held."""
    command = docker()
    if subprocess.run(
        [command, "image", "inspect", IMAGE], capture_output=True, check=False
    ).returncode:
        print("Downloading PostgreSQL 17")
        if subprocess.run([command, "pull", "-q", IMAGE], check=False).returncode:
            raise ValueError("Could not download the PostgreSQL image")


def dump(
    conn: psycopg.Connection, host: str, user: str, password: str, ca: str, *network
):
    """Take the dump and its fingerprint from one read-only snapshot."""
    if "\n" in password:
        raise ValueError("Unexpected password")
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for setting in ("TimeZone='UTC'", "DateStyle='ISO'", "search_path=pg_catalog"):
            conn.execute(f"SET LOCAL {setting}")
        snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
        source = describe(lambda text: conn.execute(text).fetchall())
        target = (
            f"host={host} port=5432 dbname=postgres user={user}"
            " sslmode=verify-full sslrootcert=/tmp/ca.crt connect_timeout=15"
        )
        script = (
            "umask 077; IFS= read -r PGPASSWORD; export PGPASSWORD; cat > /tmp/ca.crt;"
            ' exec pg_dump "$@"'
        )
        done = subprocess.run(
            [
                *(
                    docker(),
                    "run",
                    "--rm",
                    "-i",
                    "--log-driver",
                    "none",
                    *network,
                    IMAGE,
                    "sh",
                    "-c",
                    script,
                ),
                *("pg_dump", "-Fc", "-n", "tenancy", "--no-password"),
                f"--snapshot={snapshot}",
                "-d",
                target,
            ],
            input=f"{password}\n{ca}".encode(),
            capture_output=True,
            check=False,
            timeout=900,
        )
    if done.returncode or not done.stdout.startswith(b"PGDMP"):
        reason = done.stderr.decode(errors="replace").replace(password, "***")
        raise ValueError("pg_dump failed. " + reason.strip()[-300:])
    return source, done.stdout


def key(passphrase: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(passphrase.encode())


def seal(passphrase: str, source: dict, data: bytes) -> bytes:
    if len(passphrase) < 15:
        raise ValueError("Use a passphrase of at least 15 characters")
    if len(data) > LIMIT:
        raise ValueError("The dump is larger than this tool supports")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    body = json.dumps(source).encode() + b"\n" + data
    return (
        MAGIC + salt + nonce + AESGCM(key(passphrase, salt)).encrypt(nonce, body, MAGIC)
    )


def unseal(passphrase: str, blob: bytes) -> tuple[dict, bytes]:
    at = len(MAGIC)
    if blob[:at] != MAGIC:
        raise ValueError("Not a DIP backup file")
    salt, nonce, body = blob[at : at + 16], blob[at + 16 : at + 28], blob[at + 28 :]
    try:
        plain = AESGCM(key(passphrase, salt)).decrypt(nonce, body, MAGIC)
    except InvalidTag:
        raise ValueError("Wrong passphrase or damaged backup") from None
    head, data = plain.split(b"\n", 1)
    return json.loads(head), data


def rehearse(source: dict, data: bytes) -> None:
    """Restore into a container without network. Compare, then delete it."""
    command, name = docker(), "dip-restore-" + secrets.token_hex(6)

    def run(*args: str, given: bytes | None = None) -> str:
        done = subprocess.run(
            [command, *args], input=given, capture_output=True, check=False, timeout=900
        )
        if done.returncode:
            reason = done.stderr.decode(errors="replace").strip()[-300:]
            raise ValueError(f"Isolated restore failed. {reason}")
        return done.stdout.decode()

    def query(text: str) -> list[list[str]]:
        setup = "SET TimeZone='UTC'; SET DateStyle='ISO'; SET search_path=pg_catalog;\n"
        out = run(
            *("exec", "-i", name, "psql", "-XqAt", "-U", "restore", "-d", "postgres"),
            *("-v", "ON_ERROR_STOP=1", "-f", "-"),
            given=(
                setup + "SELECT coalesce(json_agg(ARRAY("
                "SELECT value FROM json_each_text(row_to_json(q)))),'[]') "
                f"FROM ({text}) q"
            ).encode(),
        )
        return json.loads(out)

    try:
        run(
            *("run", "-d", "--name", name, "--network", "none"),
            *("-e", "POSTGRES_USER=restore", "-e", "POSTGRES_HOST_AUTH_METHOD=trust"),
            *("-e", "POSTGRES_DB=postgres", IMAGE),
        )
        for attempt in range(60):
            # The image restarts once while it initializes. TCP opens only afterwards.
            ready = subprocess.run(
                [command, "exec", name, "pg_isready", "-h", "127.0.0.1"],
                capture_output=True,
                check=False,
            )
            if not ready.returncode:
                break
            time.sleep(1)
        else:
            raise ValueError("The isolated database did not start")
        roles = "".join(f"CREATE ROLE {r} NOLOGIN;" for r in (*OWNERS, *OTHERS))
        run(
            *("exec", "-i", name, "psql", "-Xq", "-U", "restore", "-d", "postgres"),
            *("-v", "ON_ERROR_STOP=1", "-f", "-"),
            given=roles.encode(),
        )
        run(
            *("exec", "-i", name, "pg_restore", "-U", "restore", "-d", "postgres"),
            *("--exit-on-error", "--single-transaction"),
            given=data,
        )
        found = describe(query)
        if found != source:
            parts = [
                line.split("|")[:3]
                for line in set(found["shape"]) ^ set(source["shape"])
            ]
            tables = [t for t, v in source["data"].items() if found["data"].get(t) != v]
            raise ValueError(f"The restored copy differs: {sorted(parts)} {tables}")
    finally:
        subprocess.run([command, "rm", "-fv", name], capture_output=True, check=False)


def save(folder: Path, blob: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"dip-private-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dipbackup"
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "wb") as file:
        file.write(blob)
    return path


def report(source: dict) -> str:
    rows = {t: v.split(":")[0] for t, v in source["data"].items()}
    functions = sum(line.startswith("function|") for line in source["shape"])
    filled = ", ".join(f"{t} {n}" for t, n in rows.items() if n != "0")
    return f"{len(rows)} tables, {functions} functions. Rows: {filled or 'none'}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "verify", "extract"))
    parser.add_argument("--ref", help="private Supabase project")
    parser.add_argument("--demo-ref", help="excluded demo project")
    parser.add_argument("--ca", type=Path, help="Supabase CA file")
    parser.add_argument("--pooler", help="Seoul session pooler host, else detected")
    parser.add_argument("--folder", type=Path, default=Path.home() / "DIP-backups")
    parser.add_argument("--file", type=Path, help="existing backup")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        sys.exit("Run this in an interactive terminal")
    try:
        if args.action == "create":
            check_store_assignment(args.ref, args.demo_ref, args.ref)
            if not args.ca:
                raise ValueError("Supply the Supabase CA file")
            ca = verify_ca(args.ca)
            prepare()
            passphrase = getpass("New backup passphrase, 15+ characters (hidden): ")
            if len(passphrase) < 15:
                raise ValueError("Use a passphrase of at least 15 characters")
            if getpass("Repeat the passphrase (hidden): ") != passphrase:
                raise ValueError("The passphrases differ")
            password = getpass("Supabase database password (hidden): ")
            if args.pooler:
                host, connect = args.pooler, managed(args.ref, args.pooler, args.ca)
            else:
                host, connect = locate(args.ref, args.ca, password)
            print("Reading the store")
            with connect("postgres", password) as conn:
                if not inspect(conn):
                    raise ValueError("Unexpected store")
                source, data = dump(conn, host, f"postgres.{args.ref}", password, ca)
            path = save(args.folder, seal(passphrase, source, data))
            print(f"Saved {path}")
        else:
            if not args.file:
                raise ValueError("Supply --file")
            path = args.file
            if args.action == "verify":
                prepare()
            passphrase = getpass("Backup passphrase (hidden): ")
        source, data = unseal(passphrase, path.read_bytes())
        if args.action == "extract":
            target = path.with_suffix(".dump")
            with target.open("xb") as file:
                file.write(data)
            print(f"Wrote {target}. It is not encrypted. Delete it after use")
            return
        print("Restoring into an isolated container")
        rehearse(source, data)
        print(f"Verified. {report(source)}")
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Stopped. {error}")
    except psycopg.Error as error:
        sys.exit(f"Stopped. Database error {error.sqlstate or 'connection'}")
    except KeyboardInterrupt:
        sys.exit("Stopped by the operator")


if __name__ == "__main__":
    main()
