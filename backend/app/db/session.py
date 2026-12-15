import os

from sqlalchemy import Engine, create_engine, text

from app.core.config import Settings


def build_engine(settings: Settings) -> Engine:
    url = settings.sqlalchemy_url()
    serverless = os.getenv("VERCEL") == "1"
    if serverless:
        query = dict(url.query)
        query["sslmode"] = "require"
        url = url.set(query=query)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=1 if serverless else 5,
        max_overflow=0 if serverless else 10,
        pool_recycle=300 if serverless else -1,
        connect_args={"connect_timeout": 5, "prepare_threshold": None},
    )


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()


def new_session(engine: Engine):
    """Return a scoped-session context manager for internal read repositories."""
    from sqlalchemy.orm import Session

    return Session(engine)
