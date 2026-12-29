"""Windows CI. Build a temporary native runtime and test the Go-to-Python pipe."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from installer.build import native


def main():
    if os.name != "nt":
        raise RuntimeError("Requires native Windows")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        native(root, "workspace.example.org")
        # Use a canonical local path even when the runner's TEMP has an 8.3 alias.
        appdata = (root / "user").resolve()
        appdata.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
        env["LOCALAPPDATA"] = str(appdata)
        # Check the same packaged entry point separately to identify runtime
        # and private folder failures independently of the UI process pipe.
        extracted = root / "extracted"
        with ZipFile(root / "windows.zip") as z:
            z.extractall(extracted)
        probe = """import sys
sys.path.insert(0,'.')
from desktop import desktop, NATIVE
assert NATIVE
assert desktop("workspace.example.org",["run","Windows","postgresql","absent"]) == 4
"""
        subprocess.run(
            [extracted / "python.exe", "-IB", "-c", probe],
            cwd=extracted,
            env=env,
            check=True,
        )
        # No Linux payload in this test. Any accidental WSL dispatch must fail.
        (root / "agent.zip").touch()
        for name in ("bootstrap.py", "wizard.go", "native.go", "native_test.go"):
            shutil.copyfile(Path("installer") / name, root / name)
        subprocess.run(
            ["go", "test", "-v", "wizard.go", "native.go", "native_test.go"],
            cwd=root,
            check=True,
            env=env,
        )


if __name__ == "__main__":
    main()
