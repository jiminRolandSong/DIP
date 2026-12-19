"""Interactive one-shot sampling against the disposable loopback workspace."""

import sys
import warnings
from getpass import GetPassWarning, getpass

from lab.check_agent import run_once


def main() -> None:
    if not sys.stdin.isatty():
        raise SystemExit("Interactive terminal required")
    warnings.simplefilter("error", GetPassWarning)
    print("Open https://localhost:8444/ and register a synthetic PostgreSQL alias.")
    while token := getpass("Installation token (hidden, blank to finish): ").strip():
        if run_once(token) == 0:
            print(
                "Refresh your workspace. Wait for the next 15-second slot before sending again."
            )
        else:
            print("Delivery failed. Check the token and sample slot.")


if __name__ == "__main__":
    main()
