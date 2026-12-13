import psycopg
from sqlalchemy import URL

from .base import Capabilities, ProbeError, Status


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


class Postgres:
    def __init__(self, url: URL):
        self.url = url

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
                if conn.execute("""
                    SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
                        OR rolbypassrls OR has_database_privilege(current_database(),'TEMP,CREATE')
                        OR has_schema_privilege('public','CREATE')
                        OR pg_has_role('workload','MEMBER')
                    FROM pg_catalog.pg_roles WHERE rolname=current_user
                """).fetchone()[0]:
                    raise ProbeError("denied")
                row = conn.execute("""
                    SELECT d.datid, pg_has_role('pg_read_all_stats','USAGE'),
                           (SELECT query_id IS NOT NULL FROM pg_catalog.pg_stat_activity WHERE pid=pg_backend_pid()),
                           EXISTS (SELECT FROM pg_extension WHERE extname='pg_stat_statements'),
                           current_setting('track_activities') = 'on',
                           current_setting('track_counts') = 'on'
                    FROM pg_catalog.pg_stat_database d WHERE datname=current_database()
                """).fetchone()
                if not row or conn.info.server_version // 10000 != 16:
                    raise ProbeError("unsupported")
                oid, full, ids, installed, activity, counts = row
                if not counts:
                    raise ProbeError("unsupported")
                conn.execute(
                    "SELECT state, wait_event_type, query_id FROM pg_catalog.pg_stat_activity LIMIT 1"
                )
                activity_status: Status = "available" if full else "restricted"
                if not activity:
                    activity_status = "unsupported"
                statements = self._statements(conn, installed, full)
                return Capabilities(
                    engine="postgresql",
                    version=conn.info.server_version,
                    source_id=str(oid),
                    scope="database" if full else "observer",
                    transactions="available",
                    activity=activity_status,
                    statements=statements,
                    wait_attribution=activity_status if ids else "unsupported",
                )
        except psycopg.Error as error:
            raise ProbeError(reason(error)) from None

    @staticmethod
    def _statements(conn: psycopg.Connection, installed: bool, full: bool) -> Status:
        if not installed:
            return "absent"
        try:
            with conn.transaction():
                conn.execute("""SELECT queryid, calls, total_exec_time
                    FROM public.pg_stat_statements(false) LIMIT 1""")
                conn.execute(
                    "SELECT dealloc, stats_reset FROM public.pg_stat_statements_info"
                )
                if (
                    conn.execute("SHOW pg_stat_statements.track").fetchone()[0]
                    == "none"
                ):
                    return "unsupported"
                return "available" if full else "restricted"
        except psycopg.Error as error:
            return reason(error)

    def close(self) -> None:
        # Each probe owns and closes its connection, including on error.
        pass
