import base64
import hmac
import re
import subprocess
from pathlib import Path

import pytest

from deploy import hosted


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
    """ADR 0022 allows one opt-in grant. Any other place needs a new decision."""
    allowed = {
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
