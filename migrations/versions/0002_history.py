"""Bounded, per-slot history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"

metadata = sa.MetaData()
sa.Table("target", metadata, sa.Column("id", sa.Uuid, primary_key=True))

C = sa.Column
timestamp = sa.DateTime(timezone=True)
sample = sa.Table(
    "sample",
    metadata,
    C("id", sa.Uuid, primary_key=True),
    C("target_id", sa.Uuid, sa.ForeignKey("target.id"), nullable=False),
    C("slot_utc", timestamp, nullable=False),
    C("captured_at", timestamp, nullable=False),
    C("epoch", sa.Uuid, nullable=False),
    C("tick", sa.Float, nullable=False),
    C("elapsed_ms", sa.Float, nullable=False),
    C("target_time", timestamp),
    C("restart", timestamp),
    C("eviction_count", sa.BigInteger),
    C("statement_reset", timestamp),
    C("quality", JSONB, nullable=False),
    C("analysis_state", sa.String(16), nullable=False),
    sa.UniqueConstraint("target_id", "slot_utc"),
    sa.Index("ix_sample_capture", "target_id", "captured_at"),
)
database_point = sa.Table(
    "database_point",
    metadata,
    C(
        "sample_id",
        sa.Uuid,
        sa.ForeignKey("sample.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    C("commits", sa.BigInteger, nullable=False),
    C("rollbacks", sa.BigInteger, nullable=False),
    C("reset_at", timestamp),
    C("active_count", sa.Integer),
    C("lock_wait_count", sa.Integer),
)
query_group = sa.Table(
    "query_group",
    metadata,
    C("id", sa.Uuid, primary_key=True),
    C("target_id", sa.Uuid, sa.ForeignKey("target.id"), nullable=False),
    C("generation", sa.Uuid, nullable=False),
    C("engine_key", sa.String(128), nullable=False),
    sa.UniqueConstraint("target_id", "generation", "engine_key"),
)
group_point = sa.Table(
    "group_point",
    metadata,
    C(
        "sample_id",
        sa.Uuid,
        sa.ForeignKey("sample.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    C("group_id", sa.Uuid, sa.ForeignKey("query_group.id"), primary_key=True),
    C("calls", sa.BigInteger, nullable=False),
    C("total_exec_ms", sa.Float, nullable=False),
    C("lock_wait_count", sa.Integer),
    sa.Index("ix_point_group", "group_id", "sample_id"),
)

tables = (sample, database_point, query_group, group_point)


def upgrade() -> None:
    for table in tables:
        table.create(op.get_bind())
    op.execute(
        "GRANT SELECT, INSERT ON sample, database_point, query_group, group_point TO runtime"
    )
    op.execute("GRANT DELETE ON sample, query_group TO runtime")


def downgrade() -> None:
    for table in reversed(tables):
        table.drop(op.get_bind())
