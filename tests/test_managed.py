import os
import secrets
import ssl

import pytest

from dip.config import database, managed_store


@pytest.fixture
def isolated(monkeypatch):
    for key in tuple(os.environ):
        if (
            key.endswith("_PASSWORD")
            or key.startswith(("DIP_", "PG", "STORE_"))
            or key in {"TARGET_HOST", "DATABASE_URL"}
        ):
            monkeypatch.delenv(key)
    ref = "a" * 20
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("DIP_CA_FILE", ssl.get_default_verify_paths().cafile)
    monkeypatch.setenv("DIP_STORE_PROFILE", "supabase-direct")
    monkeypatch.setenv("DIP_SUPABASE_REF", ref)
    monkeypatch.setenv("STORE_HOST", f"db.{ref}.supabase.co")
    monkeypatch.setenv("RECEIVER_PASSWORD", secrets.token_hex(32))
    return ref


def test_store_tls(isolated, monkeypatch):
    direct = database("receiver")
    assert direct.database == "postgres" and direct.port == 5432
    assert direct.username == "receiver" and direct.password not in repr(direct)
    assert direct.query["sslmode"] == "verify-full" and direct.query["sslrootcert"]
    monkeypatch.setenv("DIP_STORE_PROFILE", "supabase-session")
    monkeypatch.setenv("STORE_HOST", "aws-0-us-east-1.pooler.supabase.com")
    session = database("receiver")
    assert session.username == f"receiver.{isolated}" and session.query == direct.query


@pytest.mark.parametrize(
    "key,value",
    [
        ("STORE_PORT", "6543"),
        ("DIP_STORE_PROFILE", "other"),
        ("DIP_CLOUD", "0"),
        ("STORE_HOST", "localhost"),
        ("DIP_SUPABASE_REF", "b" * 20),
        ("STORE_HOST", "db." + "a" * 20 + ".supabase.co.example.org"),
        ("DIP_CA_FILE", ""),
        ("PGHOSTADDR", "127.0.0.1"),
        ("PGOPTIONS", "x"),
        ("DATABASE_URL", "x"),
        ("MIGRATOR_PASSWORD", "x"),
        ("OBSERVER_PASSWORD", "x"),
        ("TARGET_HOST", "x"),
        ("RECEIVER_PASSWORD", " "),
    ],
)
def test_invalid_store(isolated, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError) as exc:
        database("receiver")
    assert os.environ["RECEIVER_PASSWORD"].strip() not in str(exc) or not value.strip()


@pytest.mark.parametrize(
    "role", ["migrator", "dip_maintenance", "dip_demo_cleanup", "workspace"]
)
def test_separate_credentials(isolated, monkeypatch, role):
    with pytest.raises(ValueError):
        managed_store(role)
    monkeypatch.delenv("RECEIVER_PASSWORD")
    monkeypatch.setenv(role.upper() + "_PASSWORD", secrets.token_hex(32))
    assert managed_store(role).username == role
    if role != "workspace":
        with pytest.raises(ValueError):
            database(role)
    for forbidden in ("observer", "runtime", "postgres"):
        with pytest.raises(ValueError):
            database(forbidden)
