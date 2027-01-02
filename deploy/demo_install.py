"""Print the retention installer as plain SQL for a provider SQL console.

The console runs no psql commands. This renders the reviewed files for one
enrolled triple and changes nothing else. Offline, never connects.
"""

import argparse
from pathlib import Path
from uuid import UUID

HERE = Path(__file__).parent


def render(org: UUID, agent: UUID, revision: UUID) -> str:
    lines = []
    for line in (HERE / "demo_retention.sql").read_text().splitlines():
        if line == r"\ir demo_retention_guard.sql":
            lines += (HERE / "demo_retention_guard.sql").read_text().splitlines()
        elif line == r"\set ON_ERROR_STOP on":
            continue  # One transaction. A console stops at the first error.
        elif line.startswith("\\"):
            raise ValueError("Unexpected psql command")
        else:
            lines.append(line)
    body = "\n".join(lines)
    for name, value in (("org", org), ("agent", agent), ("revision", revision)):
        if body.count(f":'{name}'") != 1:
            raise ValueError("Unexpected installer parameters")
        body = body.replace(f":'{name}'", f"'{value}'")
    start, end = "\nBEGIN;\n", "\nCOMMIT;"
    if body.count(start) != 1 or not body.endswith(end):
        raise ValueError("Expected one installer transaction")
    # The administrator lends itself migrator for this transaction only.
    return (
        body.replace(
            start,
            f"{start}GRANT migrator TO postgres WITH SET TRUE;\nSET LOCAL ROLE migrator;\n",
        ).removesuffix(end)
        + f"\nRESET ROLE;\nREVOKE SET OPTION FOR migrator FROM postgres;{end}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("org", "agent", "revision"):
        parser.add_argument(name, type=UUID)
    args = parser.parse_args()
    print(render(args.org, args.agent, args.revision), end="")


if __name__ == "__main__":
    main()
