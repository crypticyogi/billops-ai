"""Health endpoints.

live:  is the process running? Never touches the database.
ready: can the application do useful work, i.e. is the database reachable?
"""

import logging
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.db import ping

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/health", tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ok", "unavailable"]
    database: Literal["ok", "unavailable"]


@router.get("/live")
def live() -> Liveness:
    return Liveness()


# A plain "def": FastAPI runs it in a worker thread, so a slow database
# check does not block other requests.
@router.get("/ready", responses={503: {"model": Readiness}})
def ready(request: Request, response: Response) -> Readiness:
    try:
        ping(request.app.state.engine)
    except SQLAlchemyError as error:
        # Details go to the log only. The caller gets a safe, generic answer.
        logger.warning("database check failed: %s", error)
        response.status_code = 503
        return Readiness(status="unavailable", database="unavailable")
    return Readiness(status="ok", database="ok")
