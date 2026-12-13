"""Versioned assessments and linked evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
metadata = sa.MetaData()
C = sa.Column
timestamp = sa.DateTime(timezone=True)
for name in ("sample", "query_group"):
    sa.Table(name, metadata, C("id", sa.Uuid, primary_key=True))
sa.Table(
    "group_point",
    metadata,
    C("sample_id", sa.Uuid, primary_key=True),
    C("group_id", sa.Uuid, primary_key=True),
)
assessment = sa.Table(
    "assessment",
    metadata,
    C("id", sa.Uuid, primary_key=True),
    C("end_sample_id", sa.Uuid, sa.ForeignKey("sample.id"), nullable=False),
    C("rule_version", sa.String(16), nullable=False),
    C("start_at", timestamp, nullable=False),
    C("end_at", timestamp, nullable=False, index=True),
    C("result", JSONB, nullable=False),
    sa.UniqueConstraint("end_sample_id", "rule_version"),
)
finding = sa.Table(
    "finding",
    metadata,
    C("id", sa.Uuid, primary_key=True),
    C(
        "assessment_id",
        sa.Uuid,
        sa.ForeignKey("assessment.id", ondelete="CASCADE"),
        nullable=False,
    ),
    C("group_id", sa.Uuid, sa.ForeignKey("query_group.id"), nullable=False),
    C("rule_code", sa.String(48), nullable=False),
    C("details", JSONB, nullable=False),
    sa.UniqueConstraint("assessment_id", "group_id", "rule_code"),
)
evidence = sa.Table(
    "evidence",
    metadata,
    C(
        "finding_id",
        sa.Uuid,
        sa.ForeignKey("finding.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    C("sample_id", sa.Uuid, primary_key=True),
    C("group_id", sa.Uuid, nullable=False),
    C("metric", sa.String(24), primary_key=True),
    C("window", sa.String(16), nullable=False),
    sa.ForeignKeyConstraint(
        ["sample_id", "group_id"], ["group_point.sample_id", "group_point.group_id"]
    ),
    sa.Index("ix_evidence_point", "sample_id", "group_id"),
)


def upgrade() -> None:
    for table in (assessment, finding, evidence):
        table.create(op.get_bind())
    op.execute("GRANT SELECT, INSERT ON assessment, finding, evidence TO runtime")
    op.execute("GRANT DELETE ON assessment TO runtime")
    op.execute("GRANT UPDATE (analysis_state) ON sample TO runtime")
    op.execute(
        "UPDATE sample SET analysis_state='skipped' WHERE analysis_state='pending' AND EXTRACT(SECOND FROM slot_utc)<>0"
    )
    op.create_index(
        "ix_pending",
        "sample",
        ["slot_utc"],
        postgresql_where=sa.text("analysis_state='pending'"),
    )


def downgrade() -> None:
    op.drop_index("ix_pending", table_name="sample")
    op.execute("REVOKE UPDATE (analysis_state) ON sample FROM runtime")
    op.execute(
        "UPDATE sample SET analysis_state='pending' WHERE analysis_state IN ('complete','skipped')"
    )
    for table in (evidence, finding, assessment):
        table.drop(op.get_bind())
