"""Build an unsigned Windows x64 candidate on Linux x64. No publishing."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from agent_release import FILES
from dip.origin import public_host


def package(folder, host):
    env = folder / "env"
    subprocess.run(
        ["uv", "sync", "--locked", "--no-dev", "--link-mode", "copy"],
        check=True,
        env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(env)},
    )
    with ZipFile(folder / "agent.zip", "w", compression=ZIP_DEFLATED) as z:
        for name in (
            *FILES,
            "dip/onboard.py",
            "agent_release.py",
            "dip_agent_main.py",
            "dip-cloud",
            "dip-agent",
            "uv.lock",
        ):
            z.write(name)
        z.write("installer/setup_agent.py", "setup_agent.py")
        z.writestr("workspace.host", host)
        for p in sorted((env / "lib/python3.12/site-packages").rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, Path(".venv") / p.relative_to(env))


def main():
    host = public_host(sys.argv[1])
    out = Path(sys.argv[2]).resolve()
    if out.exists() or out.suffix != ".exe" or os.uname().machine != "x86_64":
        raise ValueError("Choose a fresh output path on Linux x64")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        package(folder, host)
        for name in ("bootstrap.py", "wizard.go"):
            shutil.copyfile(Path("installer") / name, folder / name)
        subprocess.run(
            [
                "go",
                "build",
                "-trimpath",
                "-ldflags",
                f"-H=windowsgui -s -w -X main.host={host}",
                "-o",
                str(out),
                "wizard.go",
            ],
            cwd=folder,
            check=True,
            env={
                **os.environ,
                "GOOS": "windows",
                "GOARCH": "amd64",
                "CGO_ENABLED": "0",
                "GOPROXY": "off",
            },
        )


if __name__ == "__main__":
    main()
