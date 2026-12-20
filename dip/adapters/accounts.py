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
    def __init__(self, url: sa.URL):
        self.engine = sa.create_engine(
            url,
            hide_parameters=True,
            pool_size=3,
            max_overflow=0,
            pool_timeout=2,
            pool_pre_ping=True,
            connect_args={
                "options": "-c statement_timeout=3000 -c search_path=pg_catalog"
            },
        )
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
            connect_args={
                "options": "-c statement_timeout=3000 -c search_path=pg_catalog"
            },
        )

    def push(self, digest: str, event: Heartbeat | Sample) -> int:
        with self.engine.begin() as conn:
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
