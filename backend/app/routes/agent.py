"""Endpoints for the billing assistant."""

from collections.abc import Iterator
from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.agent import service
from app.models import AgentRun
from app.roles import OptionalRole
from app.routes.billing import DbSession

router = APIRouter(prefix="/api/agent", tags=["agent"])


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    as_of: date


class ToolResult(BaseModel):
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class RunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: Literal["completed", "failed"]
    model: str
    answer: str | None
    error: str | None
    unverified_amounts: list[str] | None
    sources: list[str] | None
    unverified_sources: list[str] | None
    duration_ms: int


class RunResult(RunSummary):
    tool_results: list[ToolResult]


class Step(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    step_number: int
    kind: Literal["model", "tool"]
    name: str
    input: dict[str, Any] | None
    output: dict[str, Any] | None
    error: str | None
    duration_ms: int


class Trace(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question: str
    as_of: date
    model: str
    status: Literal["running", "completed", "failed"]
    answer: str | None
    error: str | None
    unverified_amounts: list[str] | None
    sources: list[str] | None
    unverified_sources: list[str] | None
    duration_ms: int | None
    steps: list[Step]


@router.post("/runs")
def ask(request: Request, session: DbSession, role: OptionalRole, body: Question) -> RunResult:
    """Ask a question. A failed run also returns 200, with status "failed" and a reason."""
    state = request.app.state
    run, tool_results = service.ask(
        session, state.chat_model, body.question, body.as_of, state.agent_timeout, role
    )
    summary = RunSummary.model_validate(run)
    return RunResult.model_validate({**summary.model_dump(), "tool_results": tool_results})


@router.post("/runs/stream", response_class=StreamingResponse)
def ask_stream(
    request: Request, session: DbSession, role: OptionalRole, body: Question
) -> StreamingResponse:
    """The same as POST /runs, but as server-sent events.

    Sends "tool_result" as soon as data is available, then "done" with the answer.
    """
    state = request.app.state

    def events() -> Iterator[str]:
        for event in service.ask_stepwise(
            session, state.chat_model, body.question, body.as_of, state.agent_timeout, role
        ):
            if isinstance(event, service.ToolFinished):
                data = ToolResult.model_validate(event.tool_result).model_dump_json()
                yield f"event: tool_result\ndata: {data}\n\n"
            else:
                data = RunSummary.model_validate(event.run).model_dump_json()
                yield f"event: done\ndata: {data}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@router.get("/runs/{run_id}")
def get_trace(session: DbSession, run_id: UUID) -> Trace:
    run = session.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return Trace.model_validate(run)
