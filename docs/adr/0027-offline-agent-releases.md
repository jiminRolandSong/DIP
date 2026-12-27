# 0027 · Signed offline updates for the local PostgreSQL agent

Approved for M24.5–M24.6 synthetic rehearsal only. Extends ADR 0026.
Keep the original checkout, launcher, Python 3.12 environment and lockfile
as the trusted bootstrap. Use a dedicated local account and encrypted
private storage. No downloader, service manager, automatic update or
server-side credential custody is introduced.

## Trust and format

The operator independently authenticates and pins a release-specific
Ed25519 public key once per installation. SSH and database keys are
unrelated. Only the offline release author handles the signing key.
Use the cryptography library. A package starts with the 64-byte signature
over the remaining JSON bytes and is capped at 1 MiB. The signature covers
the release number, product, format, wire and spool revisions, Python
series, exact uv.lock digest and the complete allowlisted source set.
Verify before parsing. Do not extract an archive or use submitted paths.
Preserve the existing PostgreSQL adapter, binding, event and spool formats.

## Transition and recovery

The launcher takes a shared Linux directory lock for use and a nonblocking
exclusive lock for a change. Each apply verifies again, rejects versions
at or below the highest accepted version, and smoke-imports the signed CLI
in a private temporary tree under isolated Python before committing.
Only apply and rollback may smoke-import candidates. Check and verify
do not execute candidate code. The launcher checks the active signature
on every invocation that uses the release. The signed CLI still has full
privileges of the Agent account. Isolation of Python imports is not a
security sandbox.

One mode 0600 file in the installation root stores the trust pin, high
water mark, active package, single rollback slot and disabled flag.
Write a sibling temporary file, fsync, atomically replace, then fsync
the directory. Failures before replace leave the old state intact.
After an uncertain directory sync, inspect version before retrying.
Rollback consumes the previous slot and keeps the high water mark. The
first rollback uses the trusted checkout. A fresh candidate must advance
past every accepted release. Neither transition migrates or removes data.
Uninstall is reversible deactivation. It leaves all credentials on disk.

The private OS account and the original checkout are trusted. This design
cannot protect against an owner replacing local state or the launcher,
a malicious signer or a compromised runtime. Never remove release.json
to repair a failure. Keep an independently protected inventory and backup.
Key replacement, production signing custody, bootstrap distribution and
incompatible upgrades require a separate release decision.
