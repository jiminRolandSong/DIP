"""Limit updates to probe capabilities and protect target registrations."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("REVOKE UPDATE, DELETE ON public.target FROM runtime")
    op.execute("GRANT UPDATE (capabilities) ON public.target TO runtime")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (capabilities) ON public.target FROM runtime")
    op.execute("GRANT UPDATE, DELETE ON public.target TO runtime")
