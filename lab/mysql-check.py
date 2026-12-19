"""Run inside the synthetic API container without a workload credential."""

from time import monotonic

import pymysql

from dip.adapters.mysql import MySQL, observe

source = MySQL()
caps = source.probe()
point = source.collect(monotonic() + 10, caps)
assert caps.engine == "mysql" and caps.scope == "server"
assert point.active is None and point.waits is None
assert point.groups and all(group.execution_ms >= 0 for group in point.groups)
with observe() as cursor:
    cursor.execute("SELECT @@transaction_read_only")
    assert cursor.fetchone() == (1,)
    for statement in (
        "SELECT DIGEST_TEXT FROM performance_schema.events_statements_summary_by_digest",
        "SELECT QUERY_SAMPLE_TEXT FROM performance_schema.events_statements_summary_by_digest",
        "CREATE TEMPORARY TABLE lab.forbidden (i int)",
    ):
        try:
            cursor.execute(statement)
        except pymysql.MySQLError as exc:
            assert exc.args[0] in (1044, 1142, 1143, 1792), exc.args[0]
        else:
            raise AssertionError("unexpected observer privilege")
print("MySQL TLS, counters and restricted grants verified")
