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
        pool_size=2,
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
            return True
    except sa.exc.SQLAlchemyError:
        return False
