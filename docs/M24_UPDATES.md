# Manual agent update drill

Use the [local installation](M24_LOCAL_PREFLIGHT.md) with synthetic data.
Run commands from a trusted checkout after `uv sync --locked`. No hosted
changes are needed. Leave the staging trial on its current image.

## Prepare an offline candidate

For disposable tests, create a fresh key outside Git on an isolated signing
machine. For a real release, wait for approved signing custody. Never use
Railway SSH keys. The following produces a lab package only.

```sh
umask 077
keys=$(mktemp -d)
openssl genpkey -algorithm Ed25519 -out "$keys/sign.pem"
openssl pkey -in "$keys/sign.pem" -pubout -out "$keys/release.pub"
.venv/bin/python -m deploy.sign_agent 0.2.0 "$keys/candidate.dip" --key "$keys/sign.pem"
```

Use a clean reviewed checkout. Transfer only the package and public key.
Authenticate the public key through a separate trusted channel before
pinning. The signer refuses to overwrite a package.

## Verify and activate

Set ROOT to the existing private installation and MEDIA to the directory
containing the public key and package. Stop the local Agent before any
change. Never stop a hosted service as part of this drill.

```sh
./dip-agent version "$ROOT"
./dip-agent trust "$ROOT" --key "$MEDIA/release.pub"
./dip-agent update "$ROOT" --check "$MEDIA/candidate.dip"
./dip-agent update "$ROOT" --verify "$MEDIA/candidate.dip"
./dip-agent update "$ROOT" --apply "$MEDIA/candidate.dip"
./dip-agent version "$ROOT"
./dip-agent doctor "$ROOT"
```

Trust is a one-time operation. Check compares versions offline. Verify
checks authenticity and compatibility even for an older candidate.
Only apply activates a newer release. Doctor probes the target read-only.
No update command starts monitoring. Use the same wrapper for subsequent
runs. Direct Python module invocation and old images bypass this launcher.

## Recover or disable

```sh
./dip-agent rollback "$ROOT"
./dip-agent version "$ROOT"
./dip-agent uninstall "$ROOT"
./dip-agent restore "$ROOT"
```

Rollback is one step. Uninstall disables launcher use and preserves the
checkout, profile, credentials, release state and SQLite queue. Restore
re-enables without starting collection. It does not recover deleted files.
Revoke credentials separately before permanently retiring a machine.
Never erase pending samples during troubleshooting.

## Repeat the tests

Run `.venv/bin/pytest -q lab/trial/test_agent_release.py` and the two
PostgreSQL rehearsals in M24_LOCAL_PREFLIGHT.md. The loopback receiver
drops the first sample connection without acknowledging it. Verify that
the same queued event and one later slot arrive once each after signed
activation. Confirm zero remaining queue entries, rollback, deactivation,
wrong password rejection and a successful fresh probe after DB restart.
The local receiver validates the token and payloads in memory. It does
not establish end-to-end persistence at a hosted receiver.
