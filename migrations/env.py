from alembic import context
from sqlalchemy import Connection, create_engine

from dip.config import database
from dip.repository import metadata


def run(connection: Connection) -> None:
    tenants = context.config.config_ini_section == "tenants"
    context.configure(
        connection=connection,
        target_metadata=None if tenants else metadata,
        version_table_schema="tenancy" if tenants else None,
    )
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    run(provided)
else:
    with create_engine(
        database("migrator"), hide_parameters=True
    ).connect() as connection:
        run(connection)
