"""Application factory. Run with: uv run uvicorn app.main:create_app --factory --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.db import build_engine
from app.logs import RequestLogMiddleware, configure_logging
from app.routes import health


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = build_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(title="BillOps AI", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    app.add_middleware(RequestLogMiddleware)
    app.include_router(health.router)
    return app
