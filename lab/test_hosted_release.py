import base64
import hmac
import json
import re
import subprocess
from pathlib import Path

import pytest

from deploy import hosted
from dip.disk import snapshot


def test_scram_keys_match_rfc_7677():
    salt = "W22ZaJ0SNY7soEsUEjb6gQ=="
    nonce = "rOprNGfwEbeRWgbNEkqO%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0"
    message = f"n=user,r={nonce[:20]},r={nonce},s={salt},i=4096,c=biws,r={nonce}"
    _, server = hosted.scram("pencil", base64.b64decode(salt), 4096)
    signature = hmac.digest(server, message.encode(), "sha256")
    assert (
        base64.b64encode(signature) == b"6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4="
    )


def test_verifier_shape_and_strength():
    password = "x" * 40
    a, b = hosted.verifier(password), hosted.verifier(password)
    pattern = re.search(r"verifier='(.+)'", Path("deploy/target/start.sh").read_text())
    assert a != b and password not in a
    script = '[[ "$1" =~ $2 ]]'
    assert (
        subprocess.run(
            ["bash", "-c", script, "-", a, pattern[1]], check=False
        ).returncode
        == 0
    )
    for weak in ("short", "é" * 40, "x" * 40 + "\n"):
        with pytest.raises(ValueError):
            hosted.verifier(weak)


@pytest.mark.parametrize("name", hosted.IMAGES)
def test_image_copies_only_reviewed_files(name):
    files = hosted.IMAGES[name]
    text = Path(files[0]).read_text()
    copied = {
        source
        for line in text.splitlines()
        if line.startswith("COPY") and "--from" not in line
        for source in line.split()[1:-1]
        if not source.startswith("--")
    }
    assert copied == set(files[1:])
    assert all(
        "@sha256:" in line for line in text.splitlines() if line.startswith("FROM ")
    )
    assert re.search(r"^USER (10001:10001|postgres)$", text, re.MULTILINE)


def test_credentials_do_not_cross_services():
    v = hosted.VARIABLES
    assert "WORKLOAD_PASSWORD" not in v["agent"] + v["target"]
    assert "OBSERVER_PASSWORD" not in v["workload"] + v["target"]
    assert not any("workload" in f for f in hosted.IMAGES["agent"])
    assert not any("agent" in f or "gateway" in f for f in hosted.IMAGES["workload"])


def test_no_upload_path():
    source = Path("deploy/hosted.py").read_text()
    assert "railway up" not in source and "subprocess" not in source


def test_statistics_grant_exists_only_for_the_synthetic_target():
    """ADR 0022 and 0048 name every place. Any other one needs a new decision."""
    allowed = {
        "deploy/observer-stats.sql",
        "dip/query_view.py",  # Text for the database owner. Never executed.
        "lab/check_own_database.py",
        "deploy/target/target.sql",
        "lab/check.sh",
        "lab/hosted.inc.sh",
        "lab/m4/run.sh",
    }
    found = {
        str(path)
        for root in ("deploy", "dip", "migrations", "lab", "workload")
        for path in Path(root).rglob("*")
        if path.suffix in {".sql", ".sh", ".py"}
        and path.name != Path(__file__).name
        and re.search(
            r"GRANT\s+pg_(read_all_stats|monitor)", path.read_text(), re.IGNORECASE
        )
    }
    assert "deploy/target/target.sql" in found and found <= allowed
    sql = Path("deploy/target/target.sql").read_text()
    assert re.search(r"\\if :stats\nGRANT pg_read_all_stats .*SET FALSE;\n\\endif", sql)
    start = Path("deploy/target/start.sh").read_text()
    assert "RAILWAY_ENVIRONMENT_NAME:-} != staging" in start


def test_volume_snapshot_is_metadata_only(tmp_path):
    queue = tmp_path / "queue.sqlite"
    queue.write_bytes(b"not a database")
    (tmp_path / "private-name").write_bytes(b"private-value")
    (tmp_path / "queue.sqlite-wal").symlink_to(queue)
    (tmp_path / "health.part").write_bytes(b"x")
    (tmp_path / "health.json").write_bytes(b"xx")
    before = queue.stat()
    report = snapshot(tmp_path)
    files = report["top_level_files"]
    assert files["queue"]["logical_bytes"] == before.st_size
    assert files["queue"]["allocated_bytes"] == before.st_blocks * 512
    assert files["health"]["logical_bytes"] == 3
    assert files["other"]["logical_bytes"] == 13
    assert report["skipped_non_regular"] == 1 and "wal" not in files
    assert "private" not in json.dumps(report)
    assert queue.stat().st_mtime_ns == before.st_mtime_ns
