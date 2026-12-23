"""Agent tests. A scripted fake model replaces the real one, so CI needs no download."""

import json
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy.orm import Session

from app.agent.grounding import find_unverified_amounts
from app.agent.llm import (
    GeminiModel,
    Message,
    ModelError,
    ModelReply,
    OllamaModel,
    ToolCall,
    build_model,
)
from app.agent.service import MAX_MODEL_CALLS, ask
from app.agent.tools import TOOLS
from app.config import Settings
from app.models import AgentRun
from app.seed import DEMO_DATE, seed
from app.services import billing


class FakeModel:
    name = "fake"

    def __init__(self, *replies: ModelReply | ModelError) -> None:
        self.replies = list(replies)
        self.received: list[list[Message]] = []

    def chat(
        self, messages: list[Message], tools: list[dict[str, Any]], timeout: float
    ) -> ModelReply:
        self.received.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, ModelError):
            raise reply
        return reply


def call(name: str, **arguments: Any) -> ModelReply:
    return ModelReply(tool_calls=[ToolCall(name, arguments)])


@pytest.fixture
def seeded(session: Session) -> Session:
    seed(session)
    return session


def run(
    session: Session, model: FakeModel, as_of: date = DEMO_DATE
) -> tuple[AgentRun, list[dict[str, Any]]]:
    return ask(session, model, "question", as_of, timeout=30)


def test_tool_result_reaches_the_model_and_the_user(seeded: Session) -> None:
    total = billing.get_summary(seeded, DEMO_DATE).outstanding_eur
    model = FakeModel(call("get_billing_summary"), ModelReply(f"Customers owe {total:,} EUR."))
    result, tool_results = run(seeded, model)
    assert result.status == "completed"
    assert result.unverified_amounts == []
    assert str(total) in model.received[1][-1]["content"]
    assert tool_results[0]["result"]["outstanding_eur"] == str(total)
    assert [(s.kind, s.name) for s in result.steps] == [
        ("model", "fake"),
        ("tool", "get_billing_summary"),
        ("model", "fake"),
    ]


def test_invented_amount_is_flagged(seeded: Session) -> None:
    result, _ = run(
        seeded, FakeModel(call("get_billing_summary"), ModelReply("They owe 1,234.56 EUR."))
    )
    assert result.unverified_amounts == ["1,234.56"]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (call("delete_invoice", invoice_number="INV-00001"), "Unknown tool"),
        (call("get_billing_summary", as_of="2020-01-01"), "Invalid arguments"),
        (call("find_invoices", limit=5000), "Invalid arguments"),
        (call("get_invoice", invoice_number="INV-99999"), "not found"),
    ],
)
def test_bad_tool_calls_are_reported_to_the_model(
    seeded: Session, reply: ModelReply, expected: str
) -> None:
    model = FakeModel(reply, ModelReply("Sorry, that did not work."))
    result, tool_results = run(seeded, model)
    assert result.status == "completed"
    assert expected in model.received[1][-1]["content"]
    assert tool_results == []
    assert expected in (result.steps[1].error or "")


def test_endless_tool_calls_are_stopped(seeded: Session) -> None:
    model = FakeModel(*[call("get_billing_summary")] * (MAX_MODEL_CALLS + 1))
    result, _ = run(seeded, model)
    assert result.status == "failed"
    assert "too many steps" in (result.error or "")
    assert len(model.received) == MAX_MODEL_CALLS


def test_expired_time_limit_stops_the_run(seeded: Session) -> None:
    result, _ = ask(seeded, FakeModel(), "question", DEMO_DATE, timeout=0)
    assert result.status == "failed"
    assert "too long" in (result.error or "")


def test_long_lists_are_shortened_for_the_model_only(seeded: Session) -> None:
    model = FakeModel(call("find_invoices", limit=20), ModelReply("Here they are."))
    _, tool_results = run(seeded, model)
    assert len(tool_results[0]["result"]["items"]) == 20
    assert "Only 5 of 400 are listed here" in model.received[1][-1]["content"]


def test_unreachable_model_gives_a_clear_error(session: Session) -> None:
    model = OllamaModel("http://127.0.0.1:9", "any")
    result, _ = ask(session, model, "question", DEMO_DATE, timeout=5)
    assert result.status == "failed"
    assert "not reachable" in (result.error or "")


def test_customer_search(seeded: Session) -> None:
    first = billing.list_customers(seeded, DEMO_DATE, limit=1).items[0]
    for search in (first.customer_number.lower(), first.name[:-3].upper()):
        found = billing.list_customers(seeded, DEMO_DATE, search=search)
        assert first.customer_number in [c.customer_number for c in found.items]
    page = billing.list_invoices(seeded, DEMO_DATE, customer_search=first.customer_number)
    assert page.total_outstanding_eur == first.outstanding_eur
    # A wildcard is searched for literally, so it does not match every customer.
    assert billing.list_customers(seeded, DEMO_DATE, search="%").total_count == 0


def test_model_cannot_choose_the_date() -> None:
    for tool in TOOLS.values():
        assert "as_of" not in tool.definition()["function"]["parameters"]["properties"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("INV-00012 of 2026-12-15 has 1,500.50 EUR open.", []),
        ("About 1,501 EUR, or 1500.5.", []),
        ("The 3 invoices from December 2026 add up to 4,501.50 EUR.", ["4,501.50"]),
        ("Total: 9999", ["9999"]),
    ],
)
def test_find_unverified_amounts(answer: str, expected: list[str]) -> None:
    assert find_unverified_amounts(answer, [{"items": [{"amount": "1500.50"}]}]) == expected


def test_api_returns_answer_and_trace(client: TestClient, seeded: Session) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.state.chat_model = FakeModel(call("get_billing_summary"), ModelReply("Done."))
    body = {"question": "How much is overdue?", "as_of": DEMO_DATE.isoformat()}
    result = client.post("/api/agent/runs", json=body).json()
    assert (result["status"], result["answer"]) == ("completed", "Done.")
    assert result["tool_results"][0]["tool"] == "get_billing_summary"

    trace = client.get(f"/api/agent/runs/{result['id']}").json()
    assert [step["kind"] for step in trace["steps"]] == ["model", "tool", "model"]


def test_api_rejects_bad_questions(client: TestClient) -> None:
    for question in ("", "   ", "x" * 501):
        body = {"question": question, "as_of": DEMO_DATE.isoformat()}
        assert client.post("/api/agent/runs", json=body).status_code == 422
    unknown = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/agent/runs/{unknown}").status_code == 404


def test_stream_sends_the_data_before_the_answer(client: TestClient, seeded: Session) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.state.chat_model = FakeModel(call("get_billing_summary"), ModelReply("Done."))
    body = {"question": "How much is overdue?", "as_of": DEMO_DATE.isoformat()}
    response = client.post("/api/agent/runs/stream", json=body)
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [block.split("\n") for block in response.text.strip().split("\n\n")]
    assert [event[0] for event in events] == ["event: tool_result", "event: done"]
    assert json.loads(events[1][1].removeprefix("data: "))["answer"] == "Done."


def test_gemini_tool_call_goes_back_unchanged(seeded: Session) -> None:
    tool_call = {
        "id": "call-1",
        "type": "function",
        "function": {"name": "get_billing_summary", "arguments": "{}"},
        "extra_content": {"google": {"thought_signature": "abc"}},
    }
    replies = [
        {"role": "assistant", "content": None, "tool_calls": [tool_call]},
        {"role": "assistant", "content": "Done."},
    ]
    requests: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer secret-key"
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": replies.pop(0)}]})

    model = GeminiModel("secret-key", "gemini-test", httpx.MockTransport(handle))
    result, _ = ask(seeded, model, "question", DEMO_DATE, timeout=30)
    assert (result.status, result.answer) == ("completed", "Done.")
    assistant, tool = requests[1]["messages"][-2:]
    assert assistant["tool_calls"] == [tool_call]
    assert tool["tool_call_id"] == "call-1"


@pytest.mark.parametrize(
    ("status", "expected"), [(429, "free limit"), (400, "GEMINI_API_KEY"), (500, "later")]
)
def test_gemini_errors_are_clear_and_do_not_leak_the_key(
    session: Session, capsys: pytest.CaptureFixture[str], status: int, expected: str
) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, text="details"))
    model = GeminiModel("secret-key", "gemini-test", transport)
    result, _ = ask(session, model, "question", DEMO_DATE, timeout=30)
    assert result.status == "failed"
    assert expected in (result.error or "")
    assert "secret-key" not in capsys.readouterr().out + (result.error or "")


def test_gemini_is_off_by_default_and_needs_a_key() -> None:
    required = {"postgres_user": "u", "postgres_password": SecretStr("p"), "postgres_db": "d"}
    local = Settings(_env_file=None, **required)
    assert isinstance(build_model(local), OllamaModel)
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        Settings(_env_file=None, agent_provider="gemini", **required)
    key = SecretStr("k")
    gemini = Settings(_env_file=None, agent_provider="gemini", gemini_api_key=key, **required)
    assert isinstance(build_model(gemini), GeminiModel)
