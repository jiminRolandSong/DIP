# 0013 · Bind one engine per installation

Accepted for the synthetic workspace. Reuse the existing adapters and v2
spool. The first accepted event binds the engine under the installation
lock. Existing v1 samples and v2 streams imply PostgreSQL. Rotation changes
the token and revision but preserves the binding. Register a new installation
for a different engine. This prevents mixing counters with different units
without granting workspace table access. A token authenticates the sender
but cannot prove that its measurements are truthful.
