"""Fixed paired workload. The only writable object is connection-local."""

import json
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

import pymysql

from dip.plans import Comparison, Measurement

QUERY = "SELECT SUM(amount) FROM orders WHERE buyer=42"


def measure(c: pymysql.cursors.Cursor) -> Measurement:
    c.execute("EXPLAIN FORMAT=JSON " + QUERY)
    plan = json.loads(c.fetchone()[0])["query_block"]
    table = plan["table"]
    timings = []
    for _ in range(12):
        start = perf_counter()
        c.execute(QUERY)
        result = c.fetchone()[0]
        timings.append((perf_counter() - start) * 1000)
        if result != sum(range(42, 10000, 1000)):
            raise RuntimeError("Unexpected lab result")
    return Measurement(
        access=table["access_type"],
        rows=table["rows_examined_per_scan"],
        cost=float(plan["cost_info"]["query_cost"]),
        median_ms=median(timings[1:]),
    )


with (
    pymysql.connect(
        host="mysql",
        user="runner",
        database="lab",
        password=Path("/run/secrets/mysql_lab").read_text().strip(),
        ssl_ca="/run/secrets/mysql_cert",
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        connect_timeout=3,
        read_timeout=10,
        write_timeout=10,
    ) as connection,
    connection.cursor() as cursor,
):
    cursor.execute("SELECT CURRENT_USER(),DATABASE(),@@version")
    account, schema, version = cursor.fetchone()
    cursor.execute("SHOW GRANTS")
    if (
        account != "runner@%"
        or schema != "lab"
        or not version.startswith("8.4.")
        or {r[0] for r in cursor.fetchall()}
        != {
            "GRANT SELECT ON `dip_synthetic_marker`.`lab_v2` TO `runner`@`%`",
            "GRANT USAGE ON *.* TO `runner`@`%`",
            "GRANT CREATE TEMPORARY TABLES ON `lab`.* TO `runner`@`%`",
        }
    ):
        raise RuntimeError("Unexpected lab identity or permissions")
    cursor.execute("SELECT id FROM dip_synthetic_marker.lab_v2")
    if cursor.fetchall() != ((1,),):
        raise RuntimeError("Missing disposable lab marker")
    cursor.execute(
        "CREATE TEMPORARY TABLE orders (buyer INT, amount INT) ENGINE=InnoDB"
    )
    cursor.executemany(
        "INSERT INTO orders VALUES (%s,%s)", [(i % 1000, i) for i in range(10000)]
    )
    connection.commit()
    before = measure(cursor)
    cursor.execute("CREATE INDEX by_buyer ON orders (buyer)")
    after = measure(cursor)
    connection.commit()
    report = Comparison(measured_at=datetime.now(UTC), before=before, after=after)
    path = Path("/reports/plan.tmp")
    path.write_text(report.model_dump_json())
    path.replace(path.with_suffix(".json"))
    print(report.model_dump_json())
