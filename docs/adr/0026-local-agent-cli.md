# 0026 · Prepare the PostgreSQL agent locally

Accepted for isolated synthetic development under M24.1–M24.4 only.
This extends ADR 0015. No hosted deployment, enrollment, credential
rotation, update or retention change.

Use a local source launcher and private files. A new directory holds an
immutable-by-convention profile and separate queue state. The setup step
never connects. The operator provisions the observer separately. Reuse the
PostgreSQL 16/18 adapter, verify-full, the v2 sender, installation binding,
token revision semantics and existing SQLite queue. No new SQL endpoint.
Keep diagnostics separate from sending. A TLS check cannot prove token
acceptance. Explicit run is the only subcommand that can submit samples.

Local disk accounting reports named file classes, logical and allocated
bytes, skipped entries and filesystem space. Never read queue contents or
export filenames. Optional 15-minute logging goes to stdout only. Hosted
log infrastructure may retain those summaries if explicitly enabled later.
It is off by default. Avoid interpreting filesystem-wide usage as Agent
ownership. Existing hosted agents remain on their original images.

Revisit service management and authenticated release packaging separately.
Do not represent a checkout launcher as a signed distribution.
