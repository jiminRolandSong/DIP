"""Extract only the embedded release, before reading any private input."""

import hashlib
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path


def install(bundle):
    if (
        sys.version_info[:2] != (3, 12)
        or os.uname().machine != "x86_64"
        or os.getuid() == 0
    ):
        raise ValueError
    os.umask(0o077)
    home = Path.home()
    if (
        home.resolve() != home
        or home.stat().st_uid != os.getuid()
        or home.stat().st_mode & 0o022
        or str(home).startswith("/mnt/")
    ):
        raise ValueError
    release = home / (".dip-agent-" + hashlib.sha256(bundle).hexdigest()[:16])
    if not os.path.lexists(release):
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            target = Path(tmp) / "release"
            target.mkdir()
            with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
                archive.extractall(target)
            for name in ("dip-agent", "dip-cloud"):
                (target / name).chmod(0o700)
            env = target / ".venv"
            (env / "bin").mkdir()
            (env / "bin/python").symlink_to(Path(sys.executable).resolve())
            (env / "pyvenv.cfg").write_text(
                f"home = {Path(sys.executable).resolve().parent}\ninclude-system-site-packages = false\n"
            )
            target.rename(release)
    if (
        release.is_symlink()
        or not release.is_dir()
        or release.stat().st_uid != os.getuid()
        or release.stat().st_mode & 0o077
    ):
        raise ValueError
    return release


def main():
    size = int(sys.argv[1])
    if not 0 < size <= 64000000:
        raise ValueError
    # Unbuffered reads leave the JSON message on the pipe for the new process.
    data = bytearray()
    while len(data) < size:
        part = os.read(0, min(65536, size - len(data)))
        if not part:
            raise ValueError
        data.extend(part)
    if hashlib.sha256(data).hexdigest() != sys.argv[2]:
        raise ValueError
    release = install(data)
    os.chdir(release)
    script = "desktop.py" if sys.argv[3:] == ["desktop"] else "setup_agent.py"
    os.execv(".venv/bin/python", [".venv/bin/python", "-IB", script])


if __name__ == "__main__":
    main()
