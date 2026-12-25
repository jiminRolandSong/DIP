"""Exercise tenant DDL and maintenance with disposable restricted logins."""

import os
import sys
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import DBAPIError

from deploy.supabase import migrate
from dip.adapters.accounts import Receiver
from dip.adapters.storage import maintain

root = Path(sys.argv[1])


def engine(role: str) -> sa.Engine:
    url = sa.URL.create(
        "postgresql+psycopg",
        username=role,
        password=(root / role).read_text(),
        database="postgres",
        host="localhost",
        port=int(sys.argv[2]),
        query={"sslmode": "verify-full", "sslrootcert": str(root / "server.crt")},
    )
    return sa.create_engine(url, hide_parameters=True, poolclass=sa.NullPool)


owner = engine("migrator")
if sys.argv[3:] == ["reject"]:
    with owner.begin() as conn:
        try:
            migrate(conn, True)
        except ValueError as exc:
            assert "Unexpected staging roles" in str(exc)
        else:
            raise AssertionError("Privileged receiver accepted")
    if os.getenv("CHECK_RECEIVER"):
        receiver = Receiver(engine("receiver").url)
        try:
            receiver.verify()
        except ValueError as exc:
            assert "Unsafe receiver" in str(exc)
        else:
            raise AssertionError("Elevated receiver passed startup")
        finally:
            receiver.engine.dispose()
    print("Rejected unsafe staging privileges")
    sys.exit(0)

with owner.begin() as conn:
    assert migrate(conn, False).startswith("Preview: empty")
    assert not conn.exec_driver_sql(
        "SELECT to_regclass('tenancy.alembic_version')"
    ).scalar()
    if os.getenv("PG_MAJOR") == "16":
        cfg = Config("alembic.ini", ini_section="tenants")
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "t006")
        assert migrate(conn, False) == "Preview: t006 -> t007"
    assert migrate(conn, True) == "Applied t007"
with owner.begin() as conn:
    assert migrate(conn, True) == "Applied t007"
    conn.exec_driver_sql("""
        INSERT INTO tenancy.organization(name) VALUES ('synthetic');
        INSERT INTO tenancy.installation(organization_id,token_hash,label)
          SELECT id,repeat('a',64),'synthetic' FROM tenancy.organization;
        INSERT INTO tenancy.observation(source,revision,event_id,slot,received,payload)
          SELECT id,revision,gen_random_uuid(),i,now()-interval '5 days','{}'
          FROM tenancy.installation CROSS JOIN generate_series(1,1002) i;
        INSERT INTO tenancy.observation(source,revision,event_id,slot,payload)
          SELECT id,revision,gen_random_uuid(),1003,'{}' FROM tenancy.installation;
        INSERT INTO tenancy.counter_sample SELECT id,15,1,0 FROM tenancy.installation
    """)
    for who in ("anon", "authenticated", "service_role"):
        assert not conn.scalar(
            sa.text("SELECT has_schema_privilege(:role,'tenancy','USAGE')"),
            {"role": who},
        )
for role in ("workspace", "receiver", "dip_maintenance"):
    with engine(role).connect() as conn:
        try:
            conn.exec_driver_sql("SELECT * FROM tenancy.observation")
        except DBAPIError as exc:
            assert exc.orig.sqlstate == "42501"
        else:
            raise AssertionError("Direct table access")
with engine("receiver").begin() as conn:
    assert (
        conn.exec_driver_sql("SELECT tenancy.remote_push('unknown',true,'{}')").scalar()
        == 401
    )
    assert not conn.exec_driver_sql(
        "SELECT has_function_privilege('tenancy.prune(integer)','EXECUTE')"
    ).scalar()
with engine("workspace").begin() as conn:
    assert not conn.exec_driver_sql(
        "SELECT has_function_privilege('tenancy.prune(integer)','EXECUTE')"
    ).scalar()

with engine("dip_maintenance").begin() as conn:
    report = maintain(conn, 3, False)
    assert (
        report["database_bytes"] > report["observation_bytes"] > 0
        and not report["applied"]
    )
    first = maintain(conn, 7, True)
    assert first["deleted_observations"] == 0 and first["deleted_counters"] == 1
    assert maintain(conn, 3, True)["deleted_observations"] == 1000
    assert maintain(conn, 3, True)["deleted_observations"] == 2
    assert maintain(conn, 3, True)["deleted_observations"] == 0
with engine("workspace").begin() as conn:
    conn.exec_driver_sql("SELECT tenancy.evaluate()")
with owner.connect() as conn:
    assert (
        conn.exec_driver_sql("SELECT count(*) FROM tenancy.observation").scalar() == 1
    )
print(
    "Verified tenant migration, role isolation, retained recent sample and bounded cleanup"
)
