# 0041 · Exercise the desktop HTTPS authority in an isolated lab

Accepted for synthetic verification only.

The Windows installer embeds an HTTPS hostname and connects on 443.
The existing command-line rehearsal uses localhost with a nonstandard
port. Preserve both contracts. Use the reserved workspace.dip.test name,
a short-lived certificate and loopback-only listeners in a disposable lab.
Reuse the managed role fixture, synthetic shop and private relay.

CI redirects name resolution inside the test process and supplies a temporary
trust bundle. Test bytes stand in for the download only in CI. Interactive
mode binds 443 directly and never publishes an unsigned candidate. The
operator controls disposable client trust and isolation separately.

No release runtime switch, TLS exception, Agent override or public route is
introduced. A successful lab run cannot authorize personal access or rollout.
See [the procedure](../M29_15_HTTPS_LAB.md).
