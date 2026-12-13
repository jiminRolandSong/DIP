import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

metadata = sa.MetaData()
target = sa.Table(
    "target",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("alias", sa.String(64), nullable=False, unique=True),
    sa.Column("engine", sa.String(32), nullable=False),
    sa.Column("generation", sa.Uuid, nullable=False),
    sa.Column("capabilities", JSONB, nullable=False),
)


def repository(url: sa.URL) -> sa.Engine:
    return sa.create_engine(
        url,
        pool_size=3,
        max_overflow=0,
        pool_timeout=2,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "options": "-c statement_timeout=2000 -c search_path=pg_catalog,public"
        },
    )


def ready(engine: sa.Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.select(target).limit(0))
            conn.execute(sa.select(assessment.c.id).limit(0))
            return True
    except sa.exc.SQLAlchemyError:
        return False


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
sa.Index(
    "ix_pending",
    sample.c.slot_utc,
    postgresql_where=sa.text("analysis_state='pending'"),
)
