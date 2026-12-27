"""PostgreSQL account operations for the isolated workspace profile."""

import secrets
from dataclasses import dataclass
from uuid import UUID

import sqlalchemy as sa
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from dip.counters import Counters, Latest
from dip.telemetry import Heartbeat, Sample


@dataclass(frozen=True)
class Identity:
    handle: str
    organization_id: UUID
    organization: str


@dataclass(frozen=True)
class Installation:
    id: UUID
    label: str
    revision: UUID
    slot: int | None
    commits: int | None
    rollbacks: int | None


class Accounts:
    def __init__(self, url: sa.URL, *, pooled: bool = False):
        self.engine = sa.create_engine(
            url,
            hide_parameters=True,
            pool_size=3,
            max_overflow=0,
            pool_timeout=2,
            pool_pre_ping=True,
            connect_args={}
            if pooled
            else {"options": "-c statement_timeout=3000 -c search_path=pg_catalog"},
        )
        if pooled:

            @sa.event.listens_for(self.engine, "begin")
            def prepare(conn):
                conn.exec_driver_sql("SET LOCAL statement_timeout='3s'")
                conn.exec_driver_sql("SET LOCAL search_path=pg_catalog")

        self.hasher = PasswordHasher()
        self.dummy = self.hasher.hash(secrets.token_urlsafe())

    def identity(self, digest: str) -> Identity | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT * FROM tenancy.identity(:digest)"), {"digest": digest}
            ).first()
            return Identity(*row) if row else None

    def authenticate(
        self, handle: str, password: str, organization: str | None, digest: str
    ) -> bool:
        if organization is not None:
            encoded = self.hasher.hash(password)
            try:
                with self.engine.begin() as conn:
                    uid = conn.scalar(
                        sa.text(
                            "SELECT tenancy.register(:handle,:encoded,:organization)"
                        ),
                        {
                            "handle": handle,
                            "encoded": encoded,
                            "organization": organization,
                        },
                    )
                    self._issue(conn, uid, digest)
            except sa.exc.IntegrityError as exc:
                if getattr(exc.orig, "sqlstate", None) == "23505":
                    return False
                raise
            return True

        with self.engine.connect() as conn:
            row = conn.execute(
                sa.text("SELECT * FROM tenancy.credentials(:handle)"),
                {"handle": handle},
            ).first()
        try:
            self.hasher.verify(row.encoded if row else self.dummy, password)
        except VerifyMismatchError:
            return False
        if not row:
            return False
        with self.engine.begin() as conn:
            self._issue(conn, row.id, digest)
        return True

    @staticmethod
    def _issue(conn: sa.Connection, uid: UUID, digest: str) -> None:
        conn.execute(
            sa.text("SELECT tenancy.issue(:uid,:digest)"),
            {"uid": uid, "digest": digest},
        )

    def logout(self, digest: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                sa.text("SELECT tenancy.sign_out(:digest)"), {"digest": digest}
            )

    def ingest(self, digest: str, point: Counters) -> int:
        with self.engine.begin() as conn:
            return conn.execute(
                sa.text("SELECT tenancy.ingest(:digest,:slot,:commits,:rollbacks)"),
                {"digest": digest, **point.model_dump()},
            ).scalar_one()

    def latest(self, digest: str) -> list[Latest]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                sa.text("SELECT * FROM tenancy.latest(:digest)"), {"digest": digest}
            )
            return [Latest(*row) for row in rows]

    def inventory(self, digest: str) -> list[Installation]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                sa.text("SELECT * FROM tenancy.inventory(:digest)"), {"digest": digest}
            )
            return [Installation(*row) for row in rows]

    def manage(
        self,
        digest: str,
        action: str,
        label: str | None,
        installation: UUID | None,
        revision: UUID | None,
        token_hash: str | None,
    ) -> UUID | None:
        with self.engine.begin() as conn:
            return conn.scalar(
                sa.text("""SELECT tenancy.manage(
              :digest,:action,:label,:installation,:revision,:token_hash)"""),
                {
                    "digest": digest,
                    "action": action,
                    "label": label,
                    "installation": installation,
                    "revision": revision,
                    "token_hash": token_hash,
                },
            )

    def push(self, digest: str, event: Heartbeat | Sample) -> int:
        with self.engine.begin() as conn:
            return conn.execute(
                sa.text("SELECT tenancy.push(:digest,:live,CAST(:body AS jsonb))"),
                {
                    "digest": digest,
                    "live": isinstance(event, Heartbeat),
                    "body": event.model_dump_json(),
                },
            ).scalar_one()

    def alerts(self, digest: str) -> dict:
        with self.engine.connect() as conn:
            return conn.execute(
                sa.text("SELECT tenancy.alerts(:digest)"), {"digest": digest}
            ).scalar_one()

    def configure(self, digest: str, settings: dict) -> bool:
        with self.engine.begin() as conn:
            return conn.execute(
                sa.text("""SELECT tenancy.configure(:digest,:source,:revision,:action,
                :threshold,:failures,:version,:incident)"""),
                {"digest": digest, **settings},
            ).scalar_one()

    def series(self, digest: str, source: UUID, start: int, end: int) -> list | None:
        with self.engine.connect() as conn:
            return conn.scalar(
                sa.text("SELECT tenancy.series(:digest,:source,:start,:end)"),
                {"digest": digest, "source": source, "start": start, "end": end},
            )

    def evaluate(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.text("SELECT tenancy.evaluate()"))
        with self.engine.begin() as conn:
            conn.execute(sa.text("SELECT tenancy.dispatch()"))


class Receiver:
    """The receiver login can only execute the quota-checked function."""

    def __init__(self, url: sa.URL):
        self.engine = sa.create_engine(
            url,
            hide_parameters=True,
            pool_size=4,
            max_overflow=0,
            pool_timeout=1,
            pool_pre_ping=True,
        )

    def verify(self) -> None:
        """Check the effective pooled identity and ingestion boundary without writes."""
        with self.engine.begin() as conn:
            self._prepare(conn)
            if not conn.exec_driver_sql("""
                SELECT current_user='receiver' AND session_user=current_user
                  AND current_database()='postgres'
                  AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole
                    OR rolreplication OR has_schema_privilege('tenancy','CREATE')
                    OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid))
                  AND has_schema_privilege('tenancy','USAGE')
                  AND has_function_privilege(
                    'tenancy.remote_push(text,boolean,jsonb)','EXECUTE')
                  AND to_regprocedure('tenancy.prune(integer)') IS NOT NULL
                  AND NOT EXISTS (
                    SELECT FROM pg_proc WHERE pronamespace='tenancy'::regnamespace
                    AND oid <> 'tenancy.remote_push(text,boolean,jsonb)'::regprocedure
                    AND has_function_privilege(oid,'EXECUTE'))
                  AND NOT EXISTS (
                    SELECT FROM pg_class WHERE relnamespace='tenancy'::regnamespace
                    AND relkind IN ('r','p','v','m')
                    AND has_table_privilege(oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE'))
                FROM pg_roles WHERE rolname=current_user
            """).scalar_one():
                raise ValueError(
                    "Unsafe receiver identity or incomplete tenant migration"
                )

    @staticmethod
    def _prepare(conn: sa.Connection) -> None:
        # Session poolers may reject libpq startup options.
        conn.exec_driver_sql("SET LOCAL statement_timeout='3s'")
        conn.exec_driver_sql("SET LOCAL search_path=pg_catalog")

    def push(self, digest: str, event: Heartbeat | Sample) -> int:
        with self.engine.begin() as conn:
            self._prepare(conn)
            return conn.scalar(
                sa.text(
                    "SELECT tenancy.remote_push(:digest,:live,CAST(:body AS jsonb))"
                ),
                {
                    "digest": digest,
                    "live": isinstance(event, Heartbeat),
                    "body": event.model_dump_json(),
                },
            )
