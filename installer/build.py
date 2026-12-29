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
        z.write("installer/desktop.py", "desktop.py")
        z.writestr("workspace.host", host)
        for p in sorted((env / "lib/python3.12/site-packages").rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, Path(".venv") / p.relative_to(env))


WINDOWS = "3.12.16-windows-x86_64-none"


def native(folder, host):
    """Resolve with uv's runtime checksums and the same dependency lock as Linux."""
    runtime = folder / "runtime"
    site = folder / "site"
    requirements = folder / "requirements.txt"
    subprocess.run(
        [
            "uv",
            "python",
            "install",
            "--install-dir",
            str(runtime),
            "--no-bin",
            "--no-registry",
            WINDOWS,
        ],
        check=True,
    )
    subprocess.run(
        [
            "uv",
            "export",
            "--locked",
            "--no-dev",
            "--no-emit-project",
            "-o",
            str(requirements),
        ],
        stdout=subprocess.DEVNULL,
        check=True,
    )
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(site),
            "--python-version",
            "3.12",
            "--python-platform",
            "x86_64-pc-windows-msvc",
            "--require-hashes",
            "--only-binary",
            ":all:",
            "-r",
            str(requirements),
        ],
        check=True,
    )
    base = runtime / ("cpython-" + WINDOWS)
    with ZipFile(folder / "windows.zip", "w", compression=ZIP_DEFLATED) as z:
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(base)
            if (
                rel.parts[0] in {"include", "libs", "Scripts", "tcl", "BUILD"}
                or "site-packages" in rel.parts
                or "__pycache__" in rel.parts
            ):
                continue
            if p.is_file() and not p.is_symlink():
                z.write(p, rel)
        for p in sorted(site.rglob("*")):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and p.relative_to(site).parts[0] != "bin"
            ):
                z.write(p, Path("Lib/site-packages") / p.relative_to(site))
        for name in (*FILES, "dip/windows.py"):
            z.write(name)
        z.write("installer/desktop.py", "desktop.py")
        z.writestr("workspace.host", host)
        if not {
            "python.exe",
            "python312.dll",
            "DLLs/_sqlite3.pyd",
            "Lib/site-packages/psycopg/__init__.py",
        } <= set(z.namelist()):
            raise ValueError("Incomplete runtime")


def main():
    host = public_host(sys.argv[1])
    out = Path(sys.argv[2]).resolve()
    if out.exists() or out.suffix != ".exe" or os.uname().machine != "x86_64":
        raise ValueError("Choose a fresh output path on Linux x64")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        package(folder, host)
        native(folder, host)
        for bundle in ("agent.zip", "windows.zip"):
            with ZipFile(folder / bundle) as runtime:
                if runtime.read("workspace.host") != host.encode("ascii"):
                    raise ValueError("Mismatched runtime destination")
        for name in ("bootstrap.py", "wizard.go", "native.go"):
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
                "native.go",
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

        if out.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("Installer exceeds download budget")


if __name__ == "__main__":
    main()
