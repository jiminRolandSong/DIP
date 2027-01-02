"""Backup file format. Synthetic values, no Docker, network or database."""

import pytest

from deploy import private_backup as backup

PHRASE = "synthetic passphrase"
SOURCE = {"shape": ["function|f"], "data": {"account": "2:7", "session": "0:0"}}


@pytest.fixture(scope="module")
def archive():
    return backup.seal(PHRASE, SOURCE, b"PGDMP\n\x00secret")


def test_round_trip_keeps_the_dump_encrypted(archive):
    assert backup.unseal(PHRASE, archive) == (SOURCE, b"PGDMP\n\x00secret")
    assert b"secret" not in archive and b"account" not in archive
    assert backup.seal(PHRASE, SOURCE, b"PGDMP\n\x00secret") != archive


@pytest.mark.parametrize("position", (len(backup.MAGIC), 40, -1))
def test_damage_is_detected(archive, position):
    changed = bytearray(archive)
    changed[position] ^= 1
    with pytest.raises(ValueError, match="damaged"):
        backup.unseal(PHRASE, bytes(changed))


def test_wrong_passphrase_and_foreign_file(archive):
    with pytest.raises(ValueError, match="Wrong passphrase"):
        backup.unseal(PHRASE + "x", archive)
    with pytest.raises(ValueError, match="Not a DIP backup"):
        backup.unseal(PHRASE, b"PGDMP")
    with pytest.raises(ValueError, match="15 characters"):
        backup.seal("short", SOURCE, b"")


def test_saved_file_is_private_and_never_overwritten(tmp_path, monkeypatch):
    path = backup.save(tmp_path / "new", b"x")
    assert path.stat().st_mode & 0o077 == 0
    monkeypatch.setattr(backup, "datetime", Fixed)
    backup.save(tmp_path, b"x")
    with pytest.raises(FileExistsError):
        backup.save(tmp_path, b"y")


class Fixed:
    @staticmethod
    def now(_):
        from datetime import UTC, datetime

        return datetime(2027, 1, 1, tzinfo=UTC)


def test_report_names_only_counts():
    assert backup.report(SOURCE) == "2 tables, 1 functions. Rows: account 2"


def test_digest_refuses_unexpected_names():
    with pytest.raises(ValueError):
        backup.digest('x"; DROP')
