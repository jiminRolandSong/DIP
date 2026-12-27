"""Offline release authoring. Supply a separate owner-only Ed25519 PEM."""

import argparse
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from agent_release import FILES, compatibility, read, verify, version


def build(key, number):
    version(number)
    root = Path(__file__).resolve().parents[1]
    sources = {name: read(root / name, 1024 * 1024).decode("utf8") for name in FILES}
    body = json.dumps(
        {"compatibility": compatibility(), "version": number, "files": sources},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    blob = key.sign(body) + body
    verify(key.public_key(), blob)
    return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    args = parser.parse_args()
    info = args.key.lstat()
    if (
        info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or Path(__file__).resolve().parents[1] in args.key.resolve().parents
    ):
        parser.error("Use a private file outside the checkout")
    key = load_pem_private_key(read(args.key, 4096), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error("Expected Ed25519")
    blob = build(key, args.version)
    with args.output.open("xb") as out:
        out.write(blob)


if __name__ == "__main__":
    main()
