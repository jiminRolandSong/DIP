"""Publish PR 89 (steady clock offset, planned incidents) to the public DIP demo.

Run from the root of the DIP checkout, signed in to railway and wrangler:

    git fetch origin main
    uv run --no-project python dip_clock.py COMMIT            # preview
    uv run --no-project python dip_clock.py COMMIT --apply

The live page does not include the M29.6 views, which are not approved for
deployment. So this builds the pages of COMMIT without them, next to the Worker
code that is already live, and stops unless the result is the reviewed one.
Uploads the code of dip-ingress on Railway and the dip-ingress Worker on
Cloudflare. Sets no variable or secret and creates no service.
"""

import argparse
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = "741e6515-5908-44f1-a230-f96d03887da2"  # dip-staging
ENVIRONMENT = "2275f202-6bd9-47ad-9cb1-a81f4c7b1c91"  # staging
HOST = "dip-ingress.dip-staging-741e6515.workers.dev"
VPC_SERVICE = "01a2acb7-7b15-72e0-b3c5-48e64a9b2b36"  # an identifier, not a secret
WORKER = "864d88a"  # the Worker code that is live
VIEWS = "6577796"  # M29.6, not deployed
REVIEWED = "a7758e07a3e6e54a756b27ae11332cfa023953ee683b213d911d855e2091cd79"


def tool(name: str) -> str:
    path = shutil.which(name)  # Finds npm.cmd and npx.cmd on Windows.
    if not path:
        raise SystemExit(f"Install {name} first")
    return path


def git(*args: str, **options) -> bytes:
    return subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        check=True,
        stdout=subprocess.PIPE,
        **options,
    ).stdout


def replace(path: Path, *pairs: tuple[str, str]) -> None:
    text = path.read_bytes().decode()
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit(f"{path.name} changed. Stop and tell Claude.")
        text = text.replace(old, new)
    path.write_bytes(text.encode())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("commit")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.commit):
        raise SystemExit("Pass the full commit that Claude sent")
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", args.commit, "origin/main"],
        capture_output=True,
    ).returncode:
        raise SystemExit("That commit is not on main. Run: git fetch origin main")
    npm, npx, railway = tool("npm"), tool("npx"), tool("railway")
    views = git("diff", "--binary", f"{VIEWS}^", VIEWS, "--", "web/demo.tsx", "web/demo")
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source, image, code = (Path(tmp, name) for name in ("source", "image", "code"))
        for path in (source, image, code):
            path.mkdir()
        with tarfile.open(
            fileobj=io.BytesIO(git("archive", args.commit, "deploy"))
        ) as tar:
            tar.extractall(code, filter="data")
        sys.path.insert(0, str(code))
        sys.dont_write_bytecode = True
        from deploy import receiver

        if not Path(receiver.__file__).resolve().is_relative_to(code.resolve()):
            raise SystemExit("Loaded the wrong deploy package")
        receiver.stage(image, args.commit, files=receiver.INGRESS_FILES)
        for commit, part in ((args.commit, "web"), (WORKER, "worker")):
            with tarfile.open(fileobj=io.BytesIO(git("archive", commit, part))) as tar:
                tar.extractall(source, filter="data")
        git("init", "-q", cwd=source)
        git("apply", "-R", "--exclude=web/demo/live.tsx", "-", input=views, cwd=source)
        replace(
            source / "web/demo/live.tsx",
            ('import("./measured").Extra & ', ""),
        )
        worker = source / "worker"
        shutil.copy(worker / "wrangler.template.jsonc", worker / "wrangler.staging.jsonc")
        replace(
            worker / "wrangler.staging.jsonc",
            ("dip-ingress.example.workers.dev", HOST),
            ("00000000-0000-0000-0000-000000000000", VPC_SERVICE),
        )
        print("Building the site", flush=True)
        subprocess.run([npm, "ci", "--silent"], cwd=source / "web", check=True)
        subprocess.run([npm, "ci", "--silent"], cwd=worker, check=True)
        subprocess.run([npm, "run", "build", "--silent"], cwd=worker, check=True)
        built = hashlib.sha256()
        for name in ("_headers", "demo.css", "demo.js", "index.html", "style.css"):
            built.update((worker / "public" / name).read_bytes())
        print("Build", built.hexdigest())
        if built.hexdigest() != REVIEWED:
            raise SystemExit("This is not the reviewed build. Stop and tell Claude.")
        if not args.apply:
            print("Preview only. Nothing was uploaded.")
            return
        for check, fix in (
            ([railway, "whoami"], "railway login"),
            ([npx, "wrangler", "whoami"], "npx wrangler@4.177.0 login"),
        ):
            # Wrangler reports a missing sign-in with exit code 0.
            done = subprocess.run(check, cwd=worker, capture_output=True)
            if done.returncode or b"not authenticated" in done.stdout + done.stderr:
                raise SystemExit(f"Sign in first: {fix}")
        print("Uploading dip-ingress. The live view restarts once.", flush=True)
        subprocess.run(
            [railway, "up", "--ci", "--project", PROJECT]
            + ["--environment", ENVIRONMENT, "--service", "dip-ingress"]
            + ["--message", f"DIP clock offset {args.commit[:12]}"],
            cwd=image,
            check=True,
        )
        print("Uploading the Worker and its pages", flush=True)
        subprocess.run(
            [npx, "wrangler", "deploy", "--config", "wrangler.staging.jsonc"]
            + ["--message", f"DIP clock offset {args.commit[:7]}"],
            cwd=worker,
            check=True,
        )
    print("Done. Tell Claude, who checks the public page.")


if __name__ == "__main__":
    main()
