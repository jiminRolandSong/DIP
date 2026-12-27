import fcntl
import json
import os

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import agent_release as release
from deploy.sign_agent import build


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "agent"
    root.mkdir(mode=0o700)
    for sub in ("profile", "data"):
        (root / sub).mkdir(mode=0o700)
    key = Ed25519PrivateKey.generate()
    pub = tmp_path / "public.pem"
    pub.write_bytes(
        key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    )
    package = tmp_path / "agent.dip"
    package.write_bytes(build(key, "0.2.0"))

    def cli(command, *args):
        return release.main([command, str(root), *map(str, args)])

    assert cli("update", "--apply", package) == 2
    assert cli("trust", "--key", pub) == 0
    assert cli("trust", "--key", pub) == 2
    return root, cli, key, package


def test_switch_replay_and_restore(setup, capsys):
    root, cli, key, path = setup
    queue = root / "data/queue.sqlite"
    queue.write_bytes(b"unchanged")
    assert cli("update", "--check", path) == 0
    assert cli("update", "--verify", path) == 0
    assert cli("version") == 0
    assert "0.1.0" in capsys.readouterr().out
    assert cli("update", "--apply", path) == 0
    path.write_bytes(build(key, "0.3.0"))
    assert cli("update", "--apply", path) == 0
    assert cli("rollback") == 0
    assert cli("update", "--apply", path) == 2
    assert cli("rollback") == 2
    assert cli("uninstall") == 0
    assert cli("status") == 2
    assert cli("restore") == 0
    assert cli("status") == 1
    assert cli("version") == 0
    assert "0.2.0" in capsys.readouterr().out.splitlines()[-1]
    assert queue.read_bytes() == b"unchanged"


@pytest.mark.parametrize(
    "fault",
    [
        "tamper",
        "foreign",
        "runtime",
        "path",
        "version",
        "oversize",
        "broken",
        "signature",
    ],
)
def test_refuse_bad_update(setup, fault):
    root, cli, key, path = setup
    before = (root / release.STATE).read_bytes()
    blob = path.read_bytes()
    doc = json.loads(blob[64:])
    if fault == "runtime":
        doc["compatibility"]["spool"] = 2
    if fault == "path":
        doc["files"]["../queue.sqlite"] = "pass"
    if fault == "version":
        doc["version"] = "0.1.0"
    if fault == "broken":
        doc["files"]["dip/cli.py"] = "raise RuntimeError()"
    body = json.dumps(doc).encode()
    signed = key.sign(body) + body
    if fault == "tamper":
        signed += b" "
    if fault == "signature":
        signed = signed[:20]
    if fault == "foreign":
        signed = build(Ed25519PrivateKey.generate(), "0.2.0")
    if fault == "oversize":
        signed = b"x" * (release.LIMIT + 1)
    path.write_bytes(signed)
    assert cli("update", "--apply", path) == 2
    assert (root / release.STATE).read_bytes() == before


def test_lock_and_failed_commit(setup, monkeypatch):
    root, cli, _key, path = setup
    before = (root / release.STATE).read_bytes()
    fd = os.open(root, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        assert cli("update", "--apply", path) == 2
        assert cli("uninstall") == 2
    finally:
        os.close(fd)

    def fail(*args):
        raise OSError("full")

    monkeypatch.setattr(os, "replace", fail)
    assert cli("update", "--apply", path) == 2
    assert (root / release.STATE).read_bytes() == before


def test_active_payload_is_reverified_before_execution(setup):
    root, cli, _, path = setup
    assert cli("update", "--apply", path) == 0
    state = root / release.STATE
    content = json.loads(state.read_text())
    content["active"] = ("A" if content["active"][0] != "A" else "B") + content[
        "active"
    ][1:]
    state.write_text(json.dumps(content))
    assert cli("version") == 2
    assert cli("status") == 2
    assert cli("rollback") == 0
    assert cli("version") == 0


def test_signed_code_selected_and_checkout_restored(setup):
    _, cli, key, path = setup
    payload = json.loads(path.read_bytes()[64:])
    payload["files"]["dip/cli.py"] = "def main(): print('fixture-only'); return 0"
    raw = json.dumps(payload).encode()
    path.write_bytes(key.sign(raw) + raw)
    assert cli("update", "--apply", path) == 0
    assert cli("status") == 0
    assert cli("rollback") == 0
    assert cli("status") == 1


def test_offline_signer_rejects_world_readable_private_key(tmp_path, monkeypatch):
    import sys

    from cryptography.hazmat.primitives.serialization import NoEncryption, PrivateFormat

    from deploy import sign_agent

    key = Ed25519PrivateKey.generate()
    private = tmp_path / "private"
    output = tmp_path / "bundle"
    private.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    monkeypatch.setattr(
        sys, "argv", ["sign_agent", "0.2.1", str(output), "--key", str(private)]
    )
    private.chmod(0o644)
    with pytest.raises(SystemExit):
        sign_agent.main()
    assert not output.exists()
    private.chmod(0o600)
    sign_agent.main()
    assert release.verify(key.public_key(), output.read_bytes())["version"] == "0.2.1"
