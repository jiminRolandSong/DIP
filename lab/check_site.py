"""Probe a disposable site without contacting any receiver."""

import time
from uuid import uuid4

from dip.agent import observe
from dip.remote import DATA, ROOT, load
from dip.spool import Spool

config, token, _, adapter = load(ROOT)
try:
    for _ in range(45):
        point = observe(adapter, uuid4(), time.time_ns(), config.engine, token)
        if point.status == "available":
            break
        time.sleep(1)
    else:
        raise SystemExit(f"Observer check failed: {point.status}")
    wrong = config.adapter(
        (ROOT / "password").read_text().strip(), str(ROOT / "cloud.crt")
    )
    try:
        if (
            observe(wrong, uuid4(), time.time_ns(), config.engine, token).status
            == "available"
        ):
            raise SystemExit("Unrelated target trust accepted")
    finally:
        wrong.close()
    spool = Spool(DATA, token)
    spool.put(point)
    spool.db.close()
    reopened = Spool(DATA, token)
    try:
        count, _, dropped = reopened.stats()
        if (count, dropped) != (1, 0):
            raise SystemExit("Queue check failed")
    finally:
        reopened.db.close()
finally:
    adapter.close()
print(f"{config.engine}: observer, TLS rejection and SQLite reopen passed. No upload.")
