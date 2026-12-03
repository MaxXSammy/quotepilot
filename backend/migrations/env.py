from alembic import context

from app.config import Settings
from app.repositories import models  # noqa: F401  (registers the tables)
from app.repositories.database import Base, make_engine

url = context.config.get_main_option("sqlalchemy.url") or Settings().database_url
engine = make_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
