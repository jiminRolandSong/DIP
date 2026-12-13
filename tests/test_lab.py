import os
from uuid import uuid4

import psycopg
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from dip.adapters.postgres import Postgres
from dip.config import database
from dip.main import create_app
from dip.repository import repository, target

pytestmark = pytest.mark.skipif(
    os.getenv("DIP_LAB") != "1", reason="isolated Compose lab only"
)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO synthetic.orders VALUES (2)",
        "CREATE TABLE public.forbidden(id int)",
        "CREATE TEMP TABLE forbidden(id int)",
        "CREATE SCHEMA forbidden",
        "SET ROLE workload",
        "SELECT public.pg_stat_statements_reset()",
    ],
)
def test_acl_even_without_read_only(sql):
    with Postgres(database("observer")).connect() as conn:
        assert conn.execute("SHOW transaction_read_only").fetchone() == ("on",)
        conn.rollback()
        conn.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql)
        conn.rollback()


def test_repository_permissions():
    engine = repository(database("runtime"))
    try:
        with engine.connect() as conn:
            conn.execute(
                target.insert().values(
                    id=uuid4(),
                    alias="fixture",
                    engine="postgresql",
                    generation=uuid4(),
                    capabilities={},
                )
            )
            assert conn.scalar(sa.select(target.c.alias)) == "fixture"
            conn.rollback()
            with pytest.raises(sa.exc.ProgrammingError) as error:
                conn.exec_driver_sql("CREATE TABLE public.forbidden(id int)")
            assert error.value.orig.sqlstate == "42501"
            conn.rollback()
    finally:
        engine.dispose()


def test_no_leaks(caplog):
    password = database("observer").password
    with Postgres(database("workload")).connect() as conn:
        conn.execute("SELECT 'synthetic-sql-canary'")
        with TestClient(create_app(), base_url="http://localhost") as client:
            response = client.get("/api/v1/health")
            assert response.status_code == 200
            assert response.json()["capabilities"]["statements"] == "restricted"
            for value in (password, "synthetic-sql-canary"):
                assert value not in response.text + caplog.text
