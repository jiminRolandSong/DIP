# 0039 · Run the Agent beside the selected loopback endpoint

Accepted for [M29.11 synthetic testing](../M29_11_DESKTOP.md). Hosted
rollout, software distribution and personal database access remain gated.

Use one signed Windows x64 setup package. Embed the Windows interpreter,
locked wheels and the existing Ubuntu payload. Run the shared v2 Agent,
SQLite queue and adapters in the selected OS. Windows and Docker Desktop
use the Windows runtime. WSL uses Ubuntu localhost. A Docker selection
describes a verified host port, without Docker socket access. Never guess
the destination, try another OS on failure or open a listener.

Bind a fresh local profile to the workspace origin, location, engine,
certificate, port and database. Recheck the adapter identity on resume.
PostgreSQL 17 receives a distinct identity namespace. A database OID can
repeat across servers. The fingerprint is a consistency check and TLS
and operator confirmation remain essential.

Keep DB credentials, target CA and installation token local. Native
Windows uses user-scoped DPAPI and private directories. Linux uses
owner-only files. Updates stay manual through reviewed signed packages.
A desktop connection test never enrolls a database. Starting ongoing
monitoring and sending the first sample are separate explicit actions.
Use foreground lifetime control and a single writer per profile.
