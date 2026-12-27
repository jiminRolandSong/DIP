"""PostgreSQL storage for the local invitation profile."""

import sqlalchemy as sa

from dip.adapters.accounts import Accounts


class PersonalAccounts(Accounts):
    """Invite-only local store. Keep the original synthetic lab independent."""

    def authenticate(self, handle, password, organization, digest):
        if organization is None:
            return super().authenticate(handle, password, None, digest)
        encoded = self.hasher.hash(password)
        try:
            with self.engine.begin() as conn:
                uid = conn.scalar(
                    sa.text("SELECT tenancy.redeem(:code,:handle,:encoded)"),
                    {"code": organization, "handle": handle, "encoded": encoded},
                )
                if uid is None:
                    return False
                self._issue(conn, uid, digest)
            return True
        except sa.exc.IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23505":
                return False
            raise

    def owner(self, digest):
        with self.engine.connect() as conn:
            return conn.scalar(
                sa.text("SELECT tenancy.owner_org(:d) IS NOT NULL"), {"d": digest}
            )

    def team(self, digest):
        with self.engine.connect() as conn:
            return conn.scalar(sa.text("SELECT tenancy.team(:d)"), {"d": digest})

    def change(self, digest, action, value):
        with self.engine.begin() as conn:
            return conn.scalar(
                sa.text("SELECT tenancy.team_action(:d,:a,:v)"),
                {"d": digest, "a": action, "v": value},
            )


class HostedAccounts(PersonalAccounts):
    """The login must never have a direct ingest or table grant."""

    def verify(self) -> None:
        with self.engine.connect() as conn:
            if not conn.exec_driver_sql("""
                SELECT current_user='workspace' AND session_user=current_user
                AND current_database()='postgres'
                AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication
                    OR has_schema_privilege('tenancy','CREATE')
                    OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid))
                AND has_schema_privilege('tenancy','USAGE')
                AND has_function_privilege('tenancy.redeem(text,text,text)','EXECUTE')
                AND NOT EXISTS (
                    SELECT FROM pg_proc WHERE pronamespace='tenancy'::regnamespace
                    AND proname IN ('push','remote_push','ingest','accept_event','accept_counter',
                    'legacy_ingest','register','owner_manage','owner_configure','prune')
                    AND has_function_privilege(oid,'EXECUTE'))
                AND NOT EXISTS (
                    SELECT FROM pg_class WHERE relnamespace='tenancy'::regnamespace
                    AND relkind IN ('r','p','v','m')
                    AND has_table_privilege(oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE'))
                FROM pg_roles WHERE rolname=current_user
            """).scalar_one():
                raise ValueError("Unsafe workspace identity")
