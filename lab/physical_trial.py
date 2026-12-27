"""Emit synthetic psql input for a disposable PostgreSQL session only."""

import json
from datetime import UTC, datetime
from uuid import UUID

from lab.sparse_trial import transform
from tests.test_performance import incident


def frames(changing, sample, keys, events):
    for i in range(5760):
        slot = 1800000000 + i * 15
        groups = [
            {
                "group": keys[j],
                "calls": 1000 + j + (i if j < changing else 0),
                "execution_us": 1000000 + j + (i * 2500 if j < changing else 0),
                "locks": 0,
            }
            for j in range(30)
        ]
        yield {
            "slot": slot,
            "payload": dict(
                sample,
                observed=slot,
                target_time=slot,
                event_id=str(events[i]),
                sequence=i,
                tick=i * 15,
                commits=i,
                queries=dict(sample["queries"], groups=groups),
            ),
        }


if __name__ == "__main__":
    from uuid import uuid4

    sample = incident()[0]["payload"]
    KEYS = [str(uuid4()) for _ in range(30)]
    EVENTS = [uuid4() for _ in range(5760)]
    for changing in (6, 30):
        print("BEGIN; SET LOCAL search_path=pg_temp,pg_catalog;")
        for name in ("original", "packed"):
            print(f"""CREATE TEMP TABLE {name} (
                source uuid,revision uuid,event_id uuid,slot bigint,received timestamptz,
                payload jsonb, PRIMARY KEY(source,event_id), UNIQUE(source,slot));
                CREATE INDEX ON {name}(received);
                COPY {name} FROM STDIN WITH (FORMAT csv, DELIMITER '|', QUOTE '~');""")
            # Write COPY data immediately after each header.
            stream = frames(changing, sample, KEYS, EVENTS)
            if name == "packed":
                stream = transform(stream)
            for row in stream:
                p = row["payload"]
                print(
                    f"{UUID(int=1)}|{UUID(int=2)}|{p['event_id']}|{row['slot']}|{datetime.fromtimestamp(row['slot'], UTC).isoformat()}|{json.dumps(p)}"
                )
            print(r"\.")
        print(f"""SELECT {changing} AS changing, pg_total_relation_size('original') AS full_bytes,
              pg_total_relation_size('packed') AS sparse_bytes;
              ROLLBACK;""")
