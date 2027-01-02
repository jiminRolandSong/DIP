# 0046 · Private connector and operator console

Accepted for the M29.20 private beta. Extends [ADR 0044](0044-private-assignment.md).

The private network runs its own cloudflared. It shares no tunnel, token,
service or project with the public demo. The launcher validates the service
name, refuses database settings and private keys, writes the public Workspace
CA to the path in [tunnel.json](../../deploy/private/tunnel.json) and replaces
itself with cloudflared. The route is managed remotely and must equal that
file. Origin TLS verification stays on.

`deploy.private_setup` is the only supported path for private secrets. An
operator runs it on a trusted PC. It prompts without echo, sends PostgreSQL a
SCRAM verifier instead of a password and passes service values to the signed-in
Railway CLI through stdin. Each listener gets its own CA. The CA private keys
are discarded, so a renewal replaces the CA and the leaf together.

`personal.sql` always creates an owner code that expires in 24 hours. The
console applies it with the digest of random bytes that nobody receives. The
store is then ready while signup stays impossible. `invite.sql` issues the real
code immediately before the first signup and closes any earlier unused one.
The migrator login is open only during these steps and is locked afterwards,
also on failure.

Service logins open only after every setting is published, in one transaction.
An open login therefore marks a live deployment and `apply` refuses it.
Replacing credentials is a separate, confirmed `rotate`. The console accepts
only a Railway project that reports the dedicated name and services and is
already assigned to the given store.

The owner raised the total ceiling to USD 20 a month on January 3, 2027.
Offline budget checks now ask for review at USD 18 and stop at USD 20. Older
documents that mention USD 13 and 15 describe earlier decisions.

Consequences: certificates expire after 365 days and nothing renews them
automatically. `rotate` replaces both service passwords and all certificates.
New database connections then fail until all three services are redeployed. Cloudflare can
read traffic between its edge and the connector. Railway and the Cloudflare
account holder remain trusted administrators.
