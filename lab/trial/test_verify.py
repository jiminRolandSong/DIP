import sqlite3

import pytest

from lab.trial.verify import PROFILES, queue, verify


def fixture(profile="smoke"):
    normal, outage = PROFILES[profile]
    restored = normal + outage
    end = restored + 30
    lines = []
    pending = set()
    for slot in range(0, end, 15):
        for site in ("remote-a", "remote-b"):
            event = f"{site}-{slot}"
            received = slot + 4
            if site == "remote-a" and normal <= slot < restored:
                received = restored + 7
                pending.add(event)
            lines.append(f"{site}|{slot}|{event}|available|{received}")
    return "\n".join(lines), pending, profile, 0, end


@pytest.mark.parametrize("profile", PROFILES)
def test_complete_history(profile):
    data = fixture(profile)
    result = verify(*data)
    assert result["topology"] == "single-host-docker"
    assert result["replayed_samples"] == PROFILES[profile][1] // 15
    assert result["last_backfill_seconds_from_scheduled_restore"] == 7
    assert "remote-a" not in str(result)


@pytest.mark.parametrize(
    "before,after",
    [
        ("remote-b|60|remote-b-60|available|64\n", ""),
        ("remote-b|60", "remote-a|60"),
        ("remote-b-60", "remote-a-60"),
        ("remote-a-60", "other-event"),
        ("available|64", "available|90"),
        ("available|127", "available|60"),
        ("available|4", "unavailable|4"),
    ],
)
def test_invalid_history(before, after):
    history, *rest = fixture()
    assert before in history
    with pytest.raises(ValueError):
        verify(history.replace(before, after, 1), *rest)


def test_queue_loss(tmp_path):
    directory = tmp_path / "queue-a"
    directory.mkdir()
    with sqlite3.connect(directory / "queue.sqlite") as db:
        db.executescript(
            "CREATE TABLE owner(dropped integer); INSERT INTO owner VALUES (1);"
        )
    with pytest.raises(ValueError, match="discarded"):
        queue(tmp_path, "a")


def test_reject_unexpected_queue_depth():
    history, pending, *rest = fixture()
    with pytest.raises(ValueError, match="depth"):
        verify(history, pending | {"orphan"}, *rest)


def test_no_release_claim_on_incomplete_window():
    history, pending, profile, start, end = fixture()
    with pytest.raises(ValueError, match="window"):
        verify(history, pending, profile, start, end - 30)
