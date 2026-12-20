"""Package the offline walkthrough locally. This command never publishes."""

import hashlib
import secrets
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ASSETS = {"demo.js", "style.css", "demo.css"}
POLICY = {
    "default-src 'none'",
    "style-src 'self'",
    "script-src 'self'",
    "connect-src 'none'",
    "base-uri 'none'",
    "form-action 'none'",
}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.policies = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if (
            tag == "meta"
            and attributes.get("http-equiv", "").lower() == "content-security-policy"
        ):
            self.policies.append(
                {
                    item.strip()
                    for item in attributes.get("content", "").split(";")
                    if item.strip()
                }
            )
        self.links.extend(value for key, value in attrs if key in {"src", "href"})


def package(root: Path, archive: Path) -> None:
    files = ASSETS | {"index.html"}
    if {p.name for p in root.iterdir()} - {".nojekyll"} != files:
        raise ValueError("Unexpected demo file set")
    data = {}
    for name in sorted(files):
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError("Expected nonempty regular assets")
        data[name] = path.read_bytes()
    page = Page()
    page.feed(data["index.html"].decode())
    page.close()
    if page.policies != [POLICY] or set(page.links) != {"./" + a for a in ASSETS}:
        raise ValueError("Unexpected demo policy or references")
    archive.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as out:
        for name, body in data.items():
            out.writestr(name, body)
        out.writestr(".nojekyll", b"")


if __name__ == "__main__":
    target = Path("measurements") / ("walkthrough-" + secrets.token_hex(6) + ".zip")
    package(Path("web/dist"), target)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target)
