"""Run the hourly job's transaction with its own login against the lab store."""

import sys
from pathlib import Path

import sqlalchemy as sa

from dip.cleanup import ROLE, prune

root = Path(sys.argv[1])


def engine(role: str) -> sa.Engine:
    return sa.create_engine(
        sa.URL.create(
            "postgresql+psycopg",
            username=role,
            password=(root / role).read_text(),
            database="retention_console",
            host="localhost",
            port=int(sys.argv[2]),
            query={"sslmode": "verify-full", "sslrootcert": str(root / "server.crt")},
        ),
        hide_parameters=True,
        poolclass=sa.NullPool,
    )


owner, job = engine("migrator"), engine(ROLE)
with owner.begin() as conn:
    conn.exec_driver_sql("""
        UPDATE tenancy.installation SET engine='postgresql';
        UPDATE tenancy.demo_scope SET enrolled_at=now()-interval '9 days';
        INSERT INTO tenancy.observation(source,revision,event_id,slot,received,payload)
          SELECT id,revision,gen_random_uuid(),n*15,
            now()-CASE WHEN n>240 THEN interval '1 day' ELSE interval '8 days' END,'{}'
          FROM tenancy.installation CROSS JOIN generate_series(1,250) n
    """)
removed, size = prune(job)
assert removed == 240 and size > 0
assert prune(job)[0] == 0
with owner.begin() as conn:
    rows = "SELECT count(*) FROM tenancy.observation"
    assert conn.exec_driver_sql(rows).scalar_one() == 10
    # The function locks its installation. A blocked run must fail, not wait.
    conn.exec_driver_sql("SELECT 1 FROM tenancy.installation FOR UPDATE")
    try:
        prune(job)
    except sa.exc.OperationalError as error:
        assert error.orig.sqlstate == "55P03"
    else:
        raise AssertionError("Cleanup ignored the lock timeout")
with job.connect() as conn:
    for sql in (rows, "SELECT tenancy.prune(7)", "SELECT * FROM tenancy.demo_scope"):
        try:
            with conn.begin():
                conn.exec_driver_sql(sql)
        except sa.exc.ProgrammingError as error:
            assert error.orig.sqlstate == "42501"
        else:
            raise AssertionError("Excess cleanup privilege")
print("Verified the cleanup login, its lock timeout and its limits")
