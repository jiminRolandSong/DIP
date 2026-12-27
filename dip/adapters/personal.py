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
