from sqlalchemy import Engine, create_engine, text

from app.core.config import Settings


def build_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.sqlalchemy_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()


def new_session(engine: Engine):
    """Return a scoped-session context manager for internal read repositories."""
    from sqlalchemy.orm import Session

    return Session(engine)
