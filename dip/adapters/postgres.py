from dataclasses import replace
from time import monotonic
from typing import Literal

import psycopg
from psycopg import sql
from sqlalchemy import URL

from dip.telemetry import LONG_SECONDS, BlockingLink, DatabaseHealth, Sessions

from .base import Capabilities, Group, ProbeError, Snapshot, Status

# Each column is a refused power. Read-only monitoring roles are the exception.
# TEMP through PUBLIC is the PostgreSQL default, see ADR 0048.
POWERS = (
    "superuser",
    "role_attributes",
    "database_create",
    "schema_create",
    "temp",
    "membership",
)
GRANTS = """
    SELECT r.rolsuper,
           r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls,
           has_database_privilege(d.oid,'CREATE'),
           EXISTS (SELECT FROM pg_catalog.pg_namespace n
                   WHERE n.nspname !~ '^pg_' AND has_schema_privilege(n.oid,'CREATE')),
           EXISTS (SELECT FROM aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
                   WHERE a.privilege_type='TEMPORARY' AND a.grantee<>0
                     AND pg_has_role(a.grantee,'MEMBER')),
           EXISTS (SELECT FROM pg_catalog.pg_roles m
                   WHERE m.oid<>r.oid AND pg_has_role(m.oid,'MEMBER')
                     AND m.rolname NOT IN ('pg_monitor','pg_read_all_stats',
                                           'pg_read_all_settings','pg_stat_scan_tables')),
           has_database_privilege(d.oid,'TEMP')
    FROM pg_catalog.pg_roles r, pg_catalog.pg_database d
    WHERE r.rolname=current_user AND d.datname=current_database()
"""

# Installed by the owner from dip/observer-functions.sql. Preferred over the grant,
# because they cannot return SQL text.
FUNCTIONS = ("activity_v1", "statements_v1", "statements_info_v1")
ACCESS = """
    SELECT (SELECT count(*) FROM pg_catalog.pg_proc p
            JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='dip' AND p.proname=ANY(%s) AND p.pronargs=0 AND p.prosecdef
              AND has_schema_privilege(n.oid,'USAGE')
              AND has_function_privilege(p.oid,'EXECUTE')),
           pg_has_role('pg_read_all_stats','USAGE')
"""


def reason(error: psycopg.Error) -> Status:
    if isinstance(
        error, (psycopg.errors.QueryCanceled, psycopg.errors.ConnectionTimeout)
    ):
        return "timeout"
    if isinstance(error, psycopg.errors.InsufficientPrivilege):
        return "denied"
    if isinstance(error, psycopg.errors.ObjectNotInPrerequisiteState):
        return "unsupported"
    return "unavailable"


def source_identity(version: int, oid: int) -> str:
    """Preserve M2 registrations and separate incompatible query ID generations."""
    major = version // 10000
    if major == 16:
        return str(oid)
    if major in (17, 18):
        return f"{major}:{oid}"
    raise ProbeError("unsupported")


class Postgres:
    def __init__(self, url: URL):
        self.url = url
        self.health_enabled = False
        self.sessions_enabled = False
        self._next_size = 0.0
        self.warnings: tuple[str, ...] = ()  # Local output only.

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(
            **self.url.translate_connect_args(username="user", database="dbname"),
            **self.url.query,
            options="-c default_transaction_read_only=on -c statement_timeout=2000 -c search_path=pg_catalog",
        )

    def probe(self) -> Capabilities:
        try:
            with self.connect() as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                *powers, temp = conn.execute(GRANTS).fetchone()
                self.warnings = ("public_temp",) if temp else ()
                if any(powers):
                    found = [
                        name for name, held in zip(POWERS, powers, strict=True) if held
                    ]
                    # A superuser holds every other power too.
                    raise ProbeError(
                        "denied", grants=tuple(found[:1] if powers[0] else found)
                    )
                row = conn.execute("""
                    SELECT d.datid,
                           (SELECT query_id IS NOT NULL FROM pg_catalog.pg_stat_activity WHERE pid=pg_backend_pid()),
                           current_setting('track_activities') = 'on',
                           current_setting('track_counts') = 'on'
                    FROM pg_catalog.pg_stat_database d WHERE datname=current_database()
                """).fetchone()
                if not row:
                    raise ProbeError("unsupported")
                oid, ids, activity, counts = row
                access = self._access(conn)
                full = access is not None
                identity = source_identity(conn.info.server_version, oid)
                if not counts:
                    raise ProbeError("unsupported")
                conn.execute(
                    "SELECT state, wait_event_type, query_id FROM pg_catalog.pg_stat_activity LIMIT 1"
                )
                activity_status: Status = "available" if full else "restricted"
                if not activity:
                    activity_status = "unsupported"
                statements = self._statements(conn, access)
                return Capabilities(
                    engine="postgresql",
                    version=conn.info.server_version,
                    source_id=identity,
                    scope="database" if full else "observer",
                    transactions="available",
                    activity=activity_status,
                    statements=statements,
                    wait_attribution=activity_status if ids else "unsupported",
                )
        except psycopg.Error as error:
            raise ProbeError(reason(error)) from None

    @staticmethod
    def _access(conn: psycopg.Connection) -> Literal["functions", "grant"] | None:
        functions, grant = conn.execute(ACCESS, (list(FUNCTIONS),)).fetchone()
        if functions == len(FUNCTIONS):
            return "functions"
        return "grant" if grant else None

    @staticmethod
    def _extension(conn: psycopg.Connection) -> sql.Identifier | None:
        """Managed services install the extension outside public."""
        row = conn.execute("""
            SELECT n.nspname FROM pg_catalog.pg_extension e
            JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace
            WHERE e.extname='pg_stat_statements'
        """).fetchone()
        return sql.Identifier(row[0]) if row else None

    @classmethod
    def _sources(
        cls, conn: psycopg.Connection, access: str | None
    ) -> tuple[sql.Composable, sql.Composable] | None:
        """Statement rows and their markers. None without the extension."""
        schema = cls._extension(conn)
        if schema is None:
            return None
        if access == "functions":
            return sql.SQL("dip.statements_v1()"), sql.SQL("dip.statements_info_v1()")
        rows = sql.SQL("""(SELECT dbid, userid, queryid, calls, total_exec_time
            FROM {}.pg_stat_statements(false)
            WHERE toplevel AND queryid IS NOT NULL
              AND userid<>(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=current_user))
        """)
        return rows.format(schema), sql.SQL("{}.pg_stat_statements_info").format(schema)

    @classmethod
    def _statements(cls, conn: psycopg.Connection, access: str | None) -> Status:
        try:
            with conn.transaction():
                sources = cls._sources(conn, access)
                if sources is None:
                    return "absent"
                if (
                    access is None
                    and not conn.execute("""
                    SELECT has_schema_privilege(extnamespace,'USAGE')
                    FROM pg_catalog.pg_extension WHERE extname='pg_stat_statements'
                """).fetchone()[0]
                ):
                    # The functions need no such right, so do not ask for it.
                    return "restricted"
                rows, marker = sources
                conn.execute(
                    sql.SQL(
                        "SELECT queryid, calls, total_exec_time FROM {} s LIMIT 1"
                    ).format(rows)
                )
                conn.execute(
                    sql.SQL("SELECT dealloc, stats_reset FROM {}").format(marker)
                )
                if (
                    conn.execute("SHOW pg_stat_statements.track").fetchone()[0]
                    == "none"
                ):
                    return "unsupported"
                return "available" if access else "restricted"
        except psycopg.Error as error:
            return reason(error)

    def close(self) -> None:
        # Each probe owns and closes its connection, including on error.
        pass

    def _health(
        self, conn: psycopg.Connection, oid: int, deadline: float
    ) -> DatabaseHealth | None:
        # Optional probes must not lose a successful transaction sample.
        try:
            with conn.transaction():
                self._budget(conn, deadline)
                row = conn.execute(
                    """
                    SELECT numbackends, current_setting('max_connections')::int,
                           blks_hit, blks_read, deadlocks, temp_files, temp_bytes
                      FROM pg_catalog.pg_stat_database WHERE datid=%s
                """,
                    (oid,),
                ).fetchone()
        except (psycopg.Error, ProbeError):
            return None
        if not row or None in row or any(v < 0 for v in row) or not row[1]:
            return None
        size = {}
        now = monotonic()
        if now >= self._next_size:
            self._next_size = now + 300
            try:
                with conn.transaction():
                    self._budget(conn, deadline)
                    value = conn.execute(
                        "SELECT pg_catalog.pg_database_size(%s::oid)", (oid,)
                    ).fetchone()[0]
                    if value is None or value < 0:
                        size["size_error"] = "unavailable"
                    else:
                        size["size_bytes"] = value
            except psycopg.Error as error:
                size["size_error"] = reason(error)
            except ProbeError:
                size["size_error"] = "timeout"
        return DatabaseHealth(
            connections=row[0],
            max_connections=row[1],
            hits=row[2],
            reads=row[3],
            deadlocks=row[4],
            temp_files=row[5],
            temp_bytes=row[6],
            **size,
        )

    def _sessions(
        self,
        conn: psycopg.Connection,
        oid: int,
        deadline: float,
        activity: Status,
        access: str | None,
    ) -> Sessions | str:
        """Only the target sees PIDs. Query lock manager details on demand."""
        if activity not in ("available", "restricted"):
            return activity
        stop = min(deadline, monotonic() + 0.5)
        functions = access == "functions"
        source = sql.SQL(
            "dip.activity_v1()" if functions else "pg_catalog.pg_stat_activity"
        )
        try:
            with conn.transaction():
                self._budget(conn, stop)
                row = conn.execute(
                    sql.SQL("""
                    WITH clients AS (
                      SELECT state, wait_event_type,
                        floor(extract(epoch FROM statement_timestamp()-query_start))::bigint AS query_s,
                        floor(extract(epoch FROM statement_timestamp()-xact_start))::bigint AS tx_s
                      FROM {source}
                      WHERE datid=%s AND pid<>pg_backend_pid() AND backend_type='client backend'
                        AND state IS NOT NULL AND state<>'disabled'
                    )
                    SELECT count(*),count(*) FILTER (WHERE state='active'),
                      count(*) FILTER (WHERE state='idle'),
                      count(*) FILTER (WHERE state IN ('idle in transaction','idle in transaction (aborted)')),
                      count(*) FILTER (WHERE state='active' AND query_s>=%s),
                      count(*) FILTER (WHERE tx_s>=%s),
                      max(query_s) FILTER (WHERE state='active' AND query_s>=0),
                      max(tx_s) FILTER (WHERE tx_s>=0),
                      count(*) FILTER (WHERE wait_event_type='Lock'),
                      {functions} OR pg_has_role('pg_read_all_stats','USAGE')
                    FROM clients
                """).format(source=source, functions=sql.Literal(functions)),
                    (oid, LONG_SECONDS, LONG_SECONDS),
                ).fetchone()
        except psycopg.Error as error:
            return reason(error)
        except ProbeError:
            return "timeout"
        total, running, idle, idle_tx, long_q, long_tx, q_age, tx_age, waiting, full = (
            row
        )
        if full and activity != "available":
            # Do not broaden visibility after a role change during this poll.
            return "restricted"
        if not full and not total:
            return "restricted"
        links = []
        partial = False
        if waiting:
            try:
                with conn.transaction():
                    self._budget(conn, stop)
                    # Ordinals cannot be correlated across polls. Keep only same-DB
                    # visible clients and at most eight lock manager lookups.
                    edges = conn.execute(
                        sql.SQL("""
                        WITH clients AS MATERIALIZED (
                          SELECT pid,row_number() OVER () AS n,state,xact_start,wait_event_type
                          FROM {source}
                          WHERE datid=%s AND pid<>pg_backend_pid() AND backend_type='client backend'
                            AND state IS NOT NULL AND state<>'disabled'
                        ), waiting AS MATERIALIZED (
                          SELECT pid,n FROM clients WHERE wait_event_type='Lock' ORDER BY n LIMIT 8
                        ), pairs AS MATERIALIZED (
                          SELECT DISTINCT w.n,w.pid,b.pid AS blocker
                          FROM waiting w LEFT JOIN LATERAL unnest(pg_catalog.pg_blocking_pids(w.pid)) b(pid) ON true
                          ORDER BY w.n,b.pid LIMIT 17
                        ), waits AS (
                          SELECT pid,min(waitstart) AS since FROM pg_catalog.pg_locks
                          WHERE NOT granted AND pid IN (SELECT pid FROM waiting) GROUP BY pid
                        )
                        SELECT b.n,p.n,
                          floor(extract(epoch FROM clock_timestamp()-l.since)*1000)::bigint,
                          b.state IN ('idle in transaction','idle in transaction (aborted)'),
                          floor(extract(epoch FROM clock_timestamp()-b.xact_start))::bigint
                        FROM pairs p LEFT JOIN clients b ON b.pid=p.blocker
                        LEFT JOIN waits l ON p.pid=l.pid ORDER BY p.n,b.n
                    """).format(source=source),
                        (oid,),
                    ).fetchall()
                partial = len(edges) > 16
                for blocker, waiter, ms, idle_blocker, age in edges[:16]:
                    if not blocker or blocker == waiter or max(blocker, waiter) > total:
                        partial = True
                        continue
                    links.append(
                        BlockingLink(
                            blocker=blocker,
                            waiter=waiter,
                            wait_ms=ms if ms is not None and ms >= 0 else None,
                            idle_transaction=idle_blocker,
                            transaction_s=age if age is not None and age >= 0 else None,
                        )
                    )
                if len({link.waiter for link in links}) > waiting:
                    links = []
                partial |= len({link.waiter for link in links}) != waiting
            except (psycopg.Error, ProbeError):
                partial = True
        return Sessions(
            visibility="database" if full else "visible",
            running=running,
            idle=idle,
            idle_tx=idle_tx,
            other=total - running - idle - idle_tx,
            long_queries=long_q,
            long_transactions=long_tx,
            oldest_query_s=q_age,
            oldest_transaction_s=tx_age,
            lock_waiters=waiting,
            links=tuple(links),
            partial=partial,
        )

    def collect(self, deadline: float, capabilities: Capabilities) -> Snapshot:
        try:
            with self.connect() as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                self._budget(conn, deadline)
                oid = int(capabilities.source_id.split(":")[-1])
                if (
                    source_identity(conn.info.server_version, oid)
                    != capabilities.source_id
                ):
                    raise ProbeError("unsupported")
                row = conn.execute(
                    """
                    SELECT clock_timestamp(), pg_postmaster_start_time(), stats_reset,
                           xact_commit, xact_rollback
                    FROM pg_catalog.pg_stat_database
                    WHERE datname=current_database() AND datid=%s
                """,
                    (oid,),
                ).fetchone()
                if row is None:
                    raise ProbeError("unavailable")
                access = self._access(conn)
                if capabilities.scope == "database" and access is None:
                    return Snapshot(*row, None, None, "restricted", "restricted")
                active = waits = events = None
                by_id = {}
                activity = capabilities.activity
                if activity == "available":
                    try:
                        with conn.transaction():
                            self._budget(conn, deadline)
                            rows = conn.execute(
                                sql.SQL("""
                                SELECT usesysid, query_id,
                                       count(*), count(*) FILTER (WHERE wait_event_type='Lock'),
                                       count(*) FILTER (WHERE wait_event_type='IO'),
                                       count(*) FILTER (WHERE wait_event_type='LWLock'),
                                       count(*) FILTER (WHERE wait_event_type NOT IN ('IO','Lock','LWLock'))
                                FROM {}
                                WHERE datname=current_database() AND pid<>pg_backend_pid()
                                  AND state='active' GROUP BY 1, 2
                            """).format(
                                    sql.SQL(
                                        "dip.activity_v1()"
                                        if access == "functions"
                                        else "pg_catalog.pg_stat_activity"
                                    )
                                )
                            ).fetchall()
                            active = sum(r[2] for r in rows)
                            waits = sum(r[3] for r in rows)
                            events = tuple(sum(r[n] for r in rows) for n in (4, 5, 6))
                            by_id = {(r[0], r[1]): r[3] for r in rows}
                    except psycopg.Error as error:
                        activity = reason(error)
                point = Snapshot(
                    *row,
                    active,
                    waits,
                    activity,
                    capabilities.statements,
                    wait_events=events,
                )
                if self.health_enabled:
                    point = replace(point, health=self._health(conn, oid, deadline))
                if self.sessions_enabled:
                    point = replace(
                        point,
                        sessions=self._sessions(
                            conn, oid, deadline, capabilities.activity, access
                        ),
                    )
                if capabilities.statements != "available":
                    return point
                try:
                    with conn.transaction():
                        self._budget(conn, deadline)
                        sources = self._sources(conn, access)
                        if sources is None:
                            return replace(point, statements="absent")
                        source, info = sources
                        marker = sql.SQL("SELECT dealloc, stats_reset FROM {}").format(
                            info
                        )
                        before = conn.execute(marker).fetchone()
                        rows = conn.execute(
                            # Every login except the observer itself. Never the text.
                            sql.SQL("""
                            SELECT dbid, userid, queryid, calls, total_exec_time
                            FROM {} s WHERE dbid=%s
                            ORDER BY total_exec_time DESC, userid, queryid LIMIT 101
                        """).format(source),
                            (oid,),
                        ).fetchall()
                        self._budget(conn, deadline)
                        if not before or before != conn.execute(marker).fetchone():
                            return replace(point, statements="unavailable")
                        attribute = (
                            activity == "available"
                            and capabilities.wait_attribution == "available"
                            and conn.execute(
                                "SHOW pg_stat_statements.track"
                            ).fetchone()[0]
                            == "top"
                        )
                        groups = tuple(
                            Group(
                                f"{db}:{role}:{qid}:top",
                                calls,
                                ms,
                                by_id.get((role, qid), 0) if attribute else None,
                            )
                            for db, role, qid, calls, ms in rows[:100]
                        )
                        return replace(
                            point,
                            groups=groups,
                            eviction_count=before[0],
                            statement_reset=before[1],
                            truncated=len(rows) > 100,
                        )
                except psycopg.Error as error:
                    return replace(point, statements=reason(error))
        except psycopg.Error as error:
            raise ProbeError(reason(error)) from None

    @staticmethod
    def _budget(conn: psycopg.Connection, deadline: float) -> None:
        remaining = min(2000, int((deadline - monotonic()) * 1000))
        if remaining <= 0:
            raise ProbeError("timeout")
        conn.execute(
            "SELECT set_config('statement_timeout', %s, true)", (str(remaining),)
        )
