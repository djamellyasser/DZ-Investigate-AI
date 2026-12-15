from alembic import context

from app import models  # Register models for Alembic metadata.
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import build_engine


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name in (None, "banking", "regulatory")
    return True


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata,
                      include_schemas=True, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=get_settings().sqlalchemy_url(), target_metadata=Base.metadata,
        literal_binds=True, dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
elif context.config.attributes.get("connection") is not None:
    migrate(context.config.attributes["connection"])
else:
    engine = build_engine(get_settings())
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
