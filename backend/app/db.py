"""Database engine and connectivity check."""

from sqlalchemy import Engine, create_engine, text

from app.config import Settings


def build_engine(settings: Settings) -> Engine:
    """Create the engine. No connection is opened until the first query."""
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,  # replaces connections that died, e.g. after a database restart
        pool_timeout=3,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000"},
    )


def ping(engine: Engine) -> None:
    """Run a trivial query. Raises SQLAlchemyError if the database is not usable."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
