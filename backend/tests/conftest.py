"""Shared fixtures. Database tests use a separate "<name>_test" database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import build_engine
from app.main import create_app
from app.routes.billing import get_session


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    settings = Settings()
    return settings.model_copy(update={"postgres_db": f"{settings.postgres_db}_test"})


@pytest.fixture(scope="session")
def alembic_config(test_settings: Settings) -> Config:
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.attributes["settings"] = test_settings
    return config


@pytest.fixture(scope="session")
def engine(test_settings: Settings, alembic_config: Config) -> Iterator[Engine]:
    """Recreate the test database and build its schema with the real migrations."""
    admin = create_engine(Settings().database_url, isolation_level="AUTOCOMMIT")
    name = admin.dialect.identifier_preparer.quote(test_settings.postgres_db)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {name}"))
    admin.dispose()
    command.upgrade(alembic_config, "head")
    engine = build_engine(test_settings)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session whose changes are rolled back, so tests cannot affect each other."""
    with engine.connect() as connection, connection.begin() as transaction:
        # Code under test may commit. That only releases a savepoint, not this transaction.
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session, test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(test_settings)
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
