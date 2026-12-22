"""Alembic entry point. The database address comes from the application settings."""

from alembic import context

from app.config import Settings
from app.db import build_engine
from app.models import Base

# Tests pass their own settings, so they never touch the development database.
settings = context.config.attributes.get("settings") or Settings()
engine = build_engine(settings)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()

engine.dispose()
