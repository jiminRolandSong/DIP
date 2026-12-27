"""Read a single aggregate from check-managed.sh's disposable TLS store."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import psycopg

from dip.adapters.platform_metrics import store_size

root = Path(sys.argv[1])
connect = psycopg.connect


def local(**params):
    assert params["host"] == "db.aaaaaaaaaaaaaaaaaaaa.supabase.co"
    return connect(**(params | {"hostaddr": "127.0.0.1", "port": int(sys.argv[2])}))


with (
    patch.dict(
        os.environ,
        {
            "DIP_METRICS_STORE_REF": "a" * 20,
            "DIP_METRICS_STORE_PASSWORD": (root / "dip_metrics").read_text(),
            "DIP_CA_FILE": str(root / "server.crt"),
        },
        clear=True,
    ),
    patch.object(psycopg, "connect", local),
):
    assert store_size()["store_size_bytes", ""] > 0
print("Verified read-only TLS size probe with a dedicated login.")
