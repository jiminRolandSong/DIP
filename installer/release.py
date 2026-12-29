"""Prepare offline signing input or verify a detached release. Never reads a private key."""

import argparse
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature

from dip.cloud_workspace import installer, release_content, release_message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("message", "verify"))
    parser.add_argument("host")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "message":
            digest, _ = release_content(args.folder)
            sys.stdout.buffer.write(release_message(args.host, digest))
        else:
            release = installer(args.host, args.folder)
            if not release:
                parser.error("Missing DIP_SETUP_PUBLIC_KEY")
            print("Detached signature verified for SHA-256", release[0])
    except (InvalidSignature, ValueError, OSError):
        parser.error("Invalid host, release or signature")


if __name__ == "__main__":
    main()
