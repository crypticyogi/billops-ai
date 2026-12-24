"""Application factory. Run with: uv run uvicorn app.main:create_app --factory --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agent.llm import build_model
from app.config import Settings
from app.db import build_engine
from app.embeddings import SearchNotReadyError
from app.logs import RequestLogMiddleware, configure_logging
from app.routes import agent, billing, health, policies, reminders
from app.services.billing import MissingExchangeRateError, NotFoundError
from app.services.reminders import NotAllowedError, ReminderError


def not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404)


def not_allowed(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=403)


def reminder_conflict(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


def missing_rate(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=422)


def search_not_ready(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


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
    app.state.chat_model = build_model(settings)
    app.state.agent_timeout = settings.agent_timeout_seconds
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(NotFoundError, not_found)
    app.add_exception_handler(MissingExchangeRateError, missing_rate)
    app.add_exception_handler(SearchNotReadyError, search_not_ready)
    app.add_exception_handler(NotAllowedError, not_allowed)
    app.add_exception_handler(ReminderError, reminder_conflict)
    app.include_router(health.router)
    app.include_router(billing.router)
    app.include_router(agent.router)
    app.include_router(policies.router)
    app.include_router(reminders.router)
    return app
