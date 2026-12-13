from alembic import context
from sqlalchemy import create_engine

from dip.config import database
from dip.repository import metadata

with create_engine(database("migrator"), hide_parameters=True).connect() as connection:
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
