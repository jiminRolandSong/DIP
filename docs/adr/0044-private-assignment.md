# 0044 · Bind the private Workspace to reviewed assignments

Accepted for offline development. Hosting remains gated.

A valid managed TLS connection can still select the wrong project.
At app.dipcloud.dev require independently reviewed private and demo
project references and match the configured store to the private one.
Reject identical references and refuse the private settings on lab origins.
The demo reference grants no access. No demo connection is made.

Bind the in-memory owner download to an approved digest as well as
the existing detached host signature. Removing both the digest and key
restores the closed download state. Existing invitation, tenant role,
receipt and token checks remain mandatory.

These comparisons catch configuration errors. They cannot authenticate
operator assertions, inspect live provider accounts, prevent an administrator
from changing all settings or verify Windows trust. Require the
[release rehearsal](../M29_18_19.md) before first use.
