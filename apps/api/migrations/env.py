from alembic import context
from sqlalchemy import create_engine, pool

from askbase.config import get_settings

url = get_settings().database_admin_url.replace("postgresql://", "postgresql+psycopg://", 1)


def run_offline() -> None:
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
