"""Offline experiment only. Operates on complete, ordered synthetic streams."""

import json


def capacity(rows, database, observations, counters):
    stream = observations + counters
    if rows <= 0 or min(observations, counters) <= 0 or database < stream:
        raise ValueError("Invalid physical snapshot")
    return {
        n: round((database - stream + n * 40320 * stream / rows) / 1e6, 2)
        for n in (1, 3, 5, 10)
    }


def boundary(row):
    p = row["payload"]
    q = p["queries"]
    return p["epoch"], p["restart"], p["reset"], q["reset_us"], q["evictions"]


def transform(rows, *, decode=False):
    previous = None
    for original in rows:
        row = json.loads(json.dumps(original))
        groups = row["payload"]["queries"]["groups"]
        if (
            previous
            and row["slot"] % 300
            and row["slot"] == previous["slot"] + 15
            and boundary(row) == boundary(previous)
        ):
            prior = previous["payload"]["queries"]["groups"]
        else:
            prior = []
        for i, group in enumerate(groups):
            if decode and group is None:
                if i >= len(prior):
                    raise ValueError("Missing predecessor")
                groups[i] = prior[i].copy()
            elif not decode and i < len(prior) and prior[i] == group:
                groups[i] = None
        previous = row if decode else original
        yield row


def size(rows):
    return len(json.dumps(rows, separators=(",", ":")).encode())


if __name__ == "__main__":
    print("Seven-day MB", capacity(6326, 31798963, 19259392, 745472))
