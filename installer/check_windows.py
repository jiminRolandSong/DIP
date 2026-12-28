"""Windows CI. Build a temporary native runtime and test the Go-to-Python pipe."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from installer.build import native


def main():
    if os.name != "nt":
        raise RuntimeError("Requires native Windows")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        native(root, "workspace.example.org")
        # No Linux payload in this test. Any accidental WSL dispatch must fail.
        (root / "agent.zip").touch()
        for name in ("bootstrap.py", "wizard.go", "native.go", "native_test.go"):
            shutil.copyfile(Path("installer") / name, root / name)
        subprocess.run(
            ["go", "test", "-v", "wizard.go", "native.go", "native_test.go"],
            cwd=root,
            check=True,
            env={k: v for k, v in os.environ.items() if not k.startswith("PG")},
        )


if __name__ == "__main__":
    main()
