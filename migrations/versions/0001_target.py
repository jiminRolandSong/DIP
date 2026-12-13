"""Register synthetic targets without connection information."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "target",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("alias", sa.String(64), nullable=False, unique=True),
        sa.Column("engine", sa.String(32), nullable=False),
        sa.Column("generation", sa.Uuid, nullable=False),
        sa.Column("capabilities", JSONB, nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON public.target TO runtime")


def downgrade() -> None:
    op.drop_table("target")
