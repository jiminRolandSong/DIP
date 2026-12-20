from pathlib import Path
from zipfile import ZipFile

import pytest

from lab.public_release import ASSETS, package


def test_release_boundary(tmp_path):
    root = tmp_path / "demo"
    root.mkdir()
    template = Path("web/demo/index.html").read_text()
    for name in ASSETS:
        (root / name).write_text("fixture")
    page = root / "index.html"
    page.write_text(template)
    archive = tmp_path / "demo.zip"
    package(root, archive)
    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == ASSETS | {"index.html", ".nojekyll"}
    for bad in (
        template.replace("connect-src 'none'", "connect-src *"),
        template.replace("./demo.js", "https://other.test/demo.js"),
    ):
        page.write_text(bad)
        with pytest.raises(ValueError):
            package(root, tmp_path / "bad.zip")
    page.write_text(template)
    (root / ".env").touch()
    with pytest.raises(ValueError):
        package(root, tmp_path / "bad.zip")
