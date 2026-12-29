"""Exercise the Windows-to-Linux byte stream without WSL or any server."""

import base64
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from installer.build import package


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        package(home, "workspace.example.org")
        bundle = (home / "agent.zip").read_bytes()
        script = base64.b64encode(Path("installer/bootstrap.py").read_bytes()).decode()
        digest = hashlib.sha256(bundle).hexdigest()
        argv = [
            sys.executable,
            "-IB",
            "-c",
            f"import base64;exec(base64.b64decode('{script}'))",
            str(len(bundle)),
            digest,
        ]
        env = {"HOME": tmp, "PATH": "/usr/bin:/bin"}
        fields = [
            "lab1",
            "5432",
            "demo",
            "/missing/ca.crt",
            secrets.token_urlsafe(),
            secrets.token_urlsafe(),
        ]
        result = subprocess.run(
            argv,
            check=False,
            input=bundle + json.dumps(fields).encode(),
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert result.returncode == 3 and not result.stdout and not result.stderr
        desktop = subprocess.run(
            [*argv, "desktop"],
            check=False,
            input=bundle
            + json.dumps(["test", "WSL", "postgresql", *fields]).encode()
            + b"\n",
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert desktop.returncode == 14 and not desktop.stdout and not desktop.stderr
        assert not (home / ".dip-desktop").exists()
        release = home / (".dip-agent-" + digest[:16])
        assert not (home / ".dip-cloud").exists()
        assert (release / "workspace.host").read_text() == "workspace.example.org"
        assert not (release / "dip/tenants.py").exists()
        subprocess.run(
            [release / "dip-agent", "--help"], env=env, capture_output=True, check=True
        )
        subprocess.run(
            [release / "dip-cloud", "discover"],
            env=env,
            capture_output=True,
            check=True,
        )
        print("Offline bootstrap, invalid input and packaged launchers passed")


if __name__ == "__main__":
    main()
