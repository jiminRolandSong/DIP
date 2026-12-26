# M24 preparation · synthetic PostgreSQL only

Run bash lab/check-preflight.sh from the repository root after uv sync --locked.
Docker, OpenSSL and a Linux host are required. The disposable PostgreSQL 16
fixture listens on a random loopback port. It creates an isolated observer,
checks excess privilege rejection, validates a restricted connection and
rejects a mismatching server name. Its PUBLIC changes are fixture-only.

For an isolated synthetic lab, python -m lab.postgres_preflight DIR --init
--host db.test --database demo --endpoint https://receiver.test creates
a private new profile directory using the remote agent settings. Keep it
outside Git. Supply the target CA as target.crt and a mode 0600 password
file named password locally. Run python -m lab.postgres_preflight DIR to
probe the target. The observer uses verify-full and read-only transactions.
No receiver request, token, persistent queue or background service is created.

The report omits identifiers and connection parameters. Restricted activity
is a valid limited result. The existing adapter rejects TEMP privileges often
inherited from PUBLIC. Do not change shared database privileges for this
test. Customer enrollment, signed manual release and installation on actual
customer machines remain separate work.
