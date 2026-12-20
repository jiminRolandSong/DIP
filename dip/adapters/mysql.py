"""MySQL 8.4 synthetic lab. Read only counter columns over verified TLS."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

import pymysql

from .base import Capabilities, Group, ProbeError, Snapshot

STATUS = """SELECT VARIABLE_NAME, VARIABLE_VALUE FROM performance_schema.global_status
WHERE VARIABLE_NAME IN ('Uptime','Performance_schema_digest_lost')
UNION ALL
SELECT SUBSTRING_INDEX(EVENT_NAME,'/',-1), COUNT_STAR
FROM performance_schema.events_statements_summary_global_by_event_name
WHERE EVENT_NAME IN ('statement/sql/commit','statement/sql/rollback')"""
DIGESTS = """SELECT DIGEST, FIRST_SEEN, COUNT_STAR, SUM_TIMER_WAIT
FROM performance_schema.events_statements_summary_by_digest
WHERE SCHEMA_NAME=%s AND DIGEST IS NOT NULL
ORDER BY SUM_TIMER_WAIT DESC, DIGEST LIMIT 101"""
GRANTS = {
    "GRANT SELECT (`COUNT_STAR`, `EVENT_NAME`) ON `performance_schema`.`events_statements_summary_global_by_event_name` TO `observer`@`%`",
    "GRANT USAGE ON *.* TO `observer`@`%`",
    "GRANT SELECT (`COUNT_STAR`, `DIGEST`, `FIRST_SEEN`, `SCHEMA_NAME`, `SUM_TIMER_WAIT`) ON `performance_schema`.`events_statements_summary_by_digest` TO `observer`@`%`",
    "GRANT SELECT (`VARIABLE_NAME`, `VARIABLE_VALUE`) ON `performance_schema`.`global_status` TO `observer`@`%`",
}


@contextmanager
def observe(
    local: tuple[int, str, str] | None = None,
    host: str = "localhost",
) -> Iterator[pymysql.cursors.Cursor]:
    try:
        with (
            pymysql.connect(
                host=host if local else "mysql",
                port=local[0] if local else 3306,
                user="observer",
                password=local[1]
                if local
                else Path("/run/secrets/mysql_observer").read_text().strip(),
                ssl_ca=local[2] if local else "/run/secrets/mysql_cert",
                ssl_verify_cert=True,
                ssl_verify_identity=True,
                connect_timeout=2,
                read_timeout=2,
                write_timeout=2,
                autocommit=True,
            ) as conn,
            conn.cursor() as c,
        ):
            c.execute("SET SESSION TRANSACTION READ ONLY")
            c.execute("SET SESSION max_execution_time=1500, time_zone='+00:00'")
            c.execute("SHOW GRANTS")
            if {row[0] for row in c.fetchall()} != GRANTS:
                raise ProbeError("denied")
            yield c
    except pymysql.MySQLError as exc:
        raise ProbeError(
            "denied"
            if exc.args[0] in (1045, 1142, 1143)
            else "timeout"
            if exc.args[0] == 3024
            else "unavailable"
        ) from None
    except (OSError, ValueError, KeyError):
        raise ProbeError("unavailable") from None


def identity(c: pymysql.cursors.Cursor) -> Capabilities:
    c.execute(
        "SELECT @@version, @@server_uuid, @@performance_schema, @@transaction_read_only"
    )
    version, uid, enabled, readonly = c.fetchone()
    if not version.startswith("8.4.") or not enabled or not readonly:
        raise ProbeError("unsupported")
    return Capabilities(
        engine="mysql",
        version=80400 + int(version.split(".")[2].split("-")[0]),
        source_id=hashlib.sha256(uid.encode()).hexdigest(),
        scope="server",
        transactions="available",
        activity="unsupported",
        statements="available",
        wait_attribution="unsupported",
    )


class MySQL:
    restart: datetime | None = None

    def __init__(
        self,
        local: tuple[int, str, str] | None = None,
        *,
        host: str = "localhost",
        schema: str = "lab",
    ):
        self.host = host
        self.schema = schema
        self.local = local

    def probe(self) -> Capabilities:
        with observe(self.local, self.host) as c:
            caps = identity(c)
            c.execute(STATUS)
            if len(c.fetchall()) != 4:
                raise ProbeError("unsupported")
            c.execute(DIGESTS, (self.schema,))
            return caps

    def collect(self, deadline: float, capabilities: Capabilities) -> Snapshot:
        with observe(self.local, self.host) as c:
            if identity(c) != capabilities:
                raise ProbeError("unsupported")
            c.execute("SELECT UTC_TIMESTAMP(6)")
            now = c.fetchone()[0].replace(tzinfo=UTC)
            c.execute(STATUS)
            stats = {k.lower(): int(v) for k, v in c.fetchall()}
            boot = now - timedelta(seconds=stats["uptime"])
            # Uptime is quantized to seconds. Preserve equality across normal ticks.
            if self.restart is None or abs((boot - self.restart).total_seconds()) > 1:
                self.restart = boot
            c.execute(DIGESTS, (self.schema,))
            rows = c.fetchall()
            if monotonic() > deadline:
                raise ProbeError("timeout")
            groups = tuple(
                Group(f"{digest}:{first.isoformat()}", int(count), int(ps) / 1e9, None)
                for digest, first, count, ps in rows[:100]
            )
            return Snapshot(
                now,
                self.restart,
                self.restart,
                stats["commit"],
                stats["rollback"],
                None,
                None,
                "unsupported",
                "available",
                groups,
                stats["performance_schema_digest_lost"],
                self.restart,
                len(rows) > 100,
            )

    def close(self) -> None:
        pass
