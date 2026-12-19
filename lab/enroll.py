"""Interactive sampling against the disposable loopback workspace."""

import subprocess
import sys
import warnings
from getpass import GetPassWarning, getpass
from tempfile import TemporaryDirectory

from lab.check_agent import agent_env


def main() -> None:
    if not sys.stdin.isatty():
        raise SystemExit("Interactive terminal required")
    warnings.simplefilter("error", GetPassWarning)
    print("Open https://localhost:8444/ and register a synthetic PostgreSQL alias.")
    with TemporaryDirectory() as directory:
        session(directory)


def session(directory: str) -> None:
    while token := getpass("Installation token (hidden, blank to finish): ").strip():
        with subprocess.Popen(
            [sys.executable, "-m", "dip.agent", "--spool", directory],
            env=agent_env(token),
        ) as agent:
            try:
                input("Sampling every 15 seconds. Press Enter to pause this agent. ")
            finally:
                if agent.poll() is None:
                    agent.terminate()
                agent.wait(timeout=10)


if __name__ == "__main__":
    main()
