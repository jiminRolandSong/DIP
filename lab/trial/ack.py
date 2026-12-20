"""Emulate loss after server commit. Run inside the isolated agent image."""

import sqlite3

from dip.agent import send
from dip.remote import ROOT, destination, load
from dip.telemetry import Sample

config, token, context, _ = load(ROOT)
with sqlite3.connect("file:/var/lib/dip/queue.sqlite?mode=ro", uri=True) as db:
    body = db.execute("SELECT body FROM packet ORDER BY stamp LIMIT 1").fetchone()[0]
point = Sample.model_validate_json(body)
for expected in (201, 200):
    if send(point, token, context, endpoint=destination(config.endpoint)) != expected:
        raise RuntimeError("Expected initial acceptance followed by idempotent replay")
