"""Reminder tests: POL-02 rules, permissions, checks before approval, outbox and audit log."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import schemas
from app.agent.llm import ModelReply
from app.agent.service import ask, ask_stepwise
from app.agent.tools import TOOLS
from app.models import (
    AgentRun,
    AuditEvent,
    Base,
    Customer,
    ExchangeRate,
    Invoice,
    OutboxMessage,
    Payment,
    Reminder,
)
from app.services import reminders
from app.services.reminders import NotAllowedError, ReminderError
from tests.test_agent import FakeModel, call

DUE = date(2026, 6, 1)
CLERK = {"X-Demo-Role": "clerk"}
LEAD = {"X-Demo-Role": "team_lead"}


def add_invoice(session: Session, number: str = "INV-1", total: str = "100.00") -> Invoice:
    customer = session.scalar(select(Customer)) or Customer(
        customer_number="C-1", name="Test GmbH", email="billing@test.example", country="DE"
    )
    amount = Decimal(total)
    invoice = Invoice(
        invoice_number=number,
        customer=customer,
        status="issued",
        currency="EUR",
        issue_date=DUE - timedelta(days=30),
        due_date=DUE,
        net_amount=amount,
        tax_amount=Decimal(0),
        total_amount=amount,
    )
    session.add(invoice)
    session.flush()
    return invoice


def pay(session: Session, invoice: Invoice, amount: str, on: date) -> None:
    payment = Payment(
        invoice_id=invoice.id, payment_date=on, amount=Decimal(amount), status="completed"
    )
    session.add(payment)
    session.flush()


@pytest.fixture
def invoice(session: Session) -> Invoice:
    return add_invoice(session)


def late(days: int) -> date:
    return DUE + timedelta(days=days)


def draft(session: Session, days: int = 10) -> schemas.Reminder:
    return reminders.create_draft(session, "INV-1", late(days), "clerk")


def approve(
    session: Session, reminder: schemas.Reminder, days: int = 10, role: Any = "clerk"
) -> schemas.Reminder:
    return reminders.approve(session, reminder.id, late(days), role, reminder.content_hash)


def outbox_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(OutboxMessage)) or 0


def actions(session: Session, reminder: schemas.Reminder) -> list[str]:
    return [entry.action for entry in reminders.get_reminder(session, reminder.id).history]


@pytest.mark.parametrize(
    ("days", "level"),
    [(7, "first"), (20, "first"), (21, "second"), (44, "second"), (45, "final"), (300, "final")],
)
def test_days_overdue_decide_the_level(
    session: Session, invoice: Invoice, days: int, level: str
) -> None:
    reminder = draft(session, days)
    assert (reminder.level, reminder.status) == (level, "pending")
    assert "INV-1" in reminder.body
    assert "100.00 EUR" in reminder.body
    assert reminder.recipient == "billing@test.example"
    assert outbox_count(session) == 0


def test_no_draft_before_seven_days(session: Session, invoice: Invoice) -> None:
    with pytest.raises(ReminderError, match="6 days overdue"):
        draft(session, 6)


@pytest.mark.parametrize(
    ("paid", "message"), [("100.00", "already paid"), ("90.01", "below 10 EUR")]
)
def test_no_draft_for_small_or_paid_amounts(
    session: Session, invoice: Invoice, paid: str, message: str
) -> None:
    pay(session, invoice, paid, DUE)
    with pytest.raises(ReminderError, match=message):
        draft(session)


@pytest.mark.parametrize("status", ["void", "draft"])
def test_no_draft_for_invoices_that_are_not_issued(
    session: Session, invoice: Invoice, status: str
) -> None:
    invoice.status = status
    with pytest.raises(ReminderError, match=status):
        draft(session)


def test_only_one_open_draft_per_invoice(session: Session, invoice: Invoice) -> None:
    draft(session)
    with pytest.raises(ReminderError, match="already waiting"):
        draft(session, 12)
    with pytest.raises(ReminderError, match="already waiting"):
        draft(session, 8)


def test_a_new_draft_replaces_an_outdated_one(session: Session, invoice: Invoice) -> None:
    first = draft(session, 10)
    second = draft(session, 21)
    assert (first.level, second.level) == ("first", "second")
    assert actions(session, first) == ["created", "outdated"]
    assert reminders.get_reminder(session, first.id).reminder.status == "outdated"


def test_approval_writes_outbox_and_audit_log(session: Session, invoice: Invoice) -> None:
    reminder = draft(session)
    assert approve(session, reminder, 12).status == "approved"

    message = reminders.list_outbox(session).items[0]
    assert (message.reminder_id, message.recipient, message.subject, message.body) == (
        reminder.id,
        reminder.recipient,
        reminder.subject,
        reminder.body,
    )
    entry = reminders.get_reminder(session, reminder.id).history[-1]
    assert (entry.action, entry.role, entry.as_of) == ("approved", "clerk", late(12))
    assert entry.created_at is not None
    assert "by hand, not by the system" in entry.details["manual_confirmation"]
    assert entry.details["content_hash"] == reminder.content_hash


def test_repeated_approval_writes_nothing_new(session: Session, invoice: Invoice) -> None:
    reminder = draft(session)
    results = [approve(session, reminder), approve(session, reminder)]
    assert [r.status for r in results] == ["approved", "approved"]
    assert outbox_count(session) == 1
    assert actions(session, reminder) == ["created", "approved"]


@pytest.mark.parametrize(
    ("role", "days", "allowed"),
    [
        ("clerk", 7, True),
        ("clerk", 21, True),
        ("clerk", 45, False),
        ("team_lead", 7, True),
        ("team_lead", 21, True),
        ("team_lead", 45, True),
    ],
)
def test_permissions(
    session: Session, invoice: Invoice, role: Any, days: int, allowed: bool
) -> None:
    reminder = draft(session, days)
    assert (role in reminder.allowed_roles) == allowed
    if allowed:
        assert approve(session, reminder, days, role).status == "approved"
        return
    with pytest.raises(NotAllowedError):
        approve(session, reminder, days, role)
    with pytest.raises(NotAllowedError):
        reminders.reject(session, reminder.id, late(days), role, "no")
    assert actions(session, reminder) == ["created"]


def change_payment(session: Session, invoice: Invoice) -> None:
    pay(session, invoice, "40.00", late(11))


def change_status(session: Session, invoice: Invoice) -> None:
    invoice.status = "void"
    session.flush()


def change_email(session: Session, invoice: Invoice) -> None:
    session.execute(update(Customer).values(email="new@test.example"))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (change_payment, "balance has changed"),
        (change_status, "is void"),
        (change_email, "details have changed"),
    ],
)
def test_a_changed_invoice_makes_the_draft_outdated(
    session: Session, invoice: Invoice, change: Any, message: str
) -> None:
    reminder = draft(session)
    change(session, invoice)
    with pytest.raises(ReminderError, match=message):
        approve(session, reminder, 12)
    session.rollback()  # the outdated state has to be saved already
    assert actions(session, reminder) == ["created", "outdated"]
    assert outbox_count(session) == 0
    with pytest.raises(ReminderError, match="already outdated"):
        approve(session, reminder, 12)


def test_the_date_of_the_reviewer_counts(session: Session, invoice: Invoice) -> None:
    pay(session, invoice, "100.00", late(15))
    reminder = draft(session, 10)
    with pytest.raises(ReminderError, match="must not be before"):
        approve(session, reminder, 9)
    assert reminders.get_reminder(session, reminder.id).reminder.status == "pending"
    with pytest.raises(ReminderError, match="already paid"):
        approve(session, reminder, 15)


def test_level_has_to_be_current(session: Session, invoice: Invoice) -> None:
    reminder = draft(session, 20)
    with pytest.raises(ReminderError, match="needs the second reminder"):
        approve(session, reminder, 21)


def test_approval_needs_the_reviewed_text(session: Session, invoice: Invoice) -> None:
    reminder = draft(session)
    with pytest.raises(ReminderError, match="not the text"):
        reminders.approve(session, reminder.id, late(10), "clerk", "0" * 64)
    # Someone changes the stored text behind the back of the reviewer.
    session.execute(update(Reminder).values(body="Pay to another account"))
    with pytest.raises(ReminderError, match="stored text was changed"):
        approve(session, reminder)
    assert outbox_count(session) == 0


def test_levels_do_not_repeat_or_go_back(session: Session, invoice: Invoice) -> None:
    approve(session, draft(session, 21), 21)
    for days in (10, 30):
        with pytest.raises(ReminderError, match="already approved"):
            draft(session, days)
    assert draft(session, 45).level == "final"


def test_rejection_allows_a_new_draft(session: Session, invoice: Invoice) -> None:
    reminder = draft(session)
    for _ in range(2):
        result = reminders.reject(session, reminder.id, late(10), "clerk", "Customer called")
        assert result.status == "rejected"
    history = reminders.get_reminder(session, reminder.id).history
    assert [entry.action for entry in history] == ["created", "rejected"]
    assert history[-1].details == {"reason": "Customer called"}
    with pytest.raises(ReminderError, match="already rejected"):
        approve(session, reminder)
    assert draft(session).status == "pending"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_events SET role = 'team_lead'",
        "DELETE FROM audit_events",
        "TRUNCATE audit_events",
    ],
)
def test_audit_log_cannot_be_changed(session: Session, invoice: Invoice, statement: str) -> None:
    draft(session)
    with pytest.raises(DBAPIError, match="cannot be changed or deleted"):
        session.execute(text(statement))


def test_api_workflow(client: TestClient, session: Session, invoice: Invoice) -> None:
    as_of = late(45).isoformat()
    new = {"invoice_number": "INV-1", "as_of": as_of}
    assert client.post("/api/reminders", json=new).status_code == 401
    assert client.post("/api/reminders", json=new, headers={"X-Demo-Role": "x"}).status_code == 422
    unknown = {**new, "invoice_number": "nope"}
    assert client.post("/api/reminders", json=unknown, headers=CLERK).status_code == 404
    created = client.post("/api/reminders", json=new, headers=CLERK)
    assert created.status_code == 201
    assert client.post("/api/reminders", json=new, headers=CLERK).status_code == 409

    reminder = created.json()
    url = f"/api/reminders/{reminder['id']}"
    body: dict[str, Any] = {"as_of": as_of, "content_hash": reminder["content_hash"]}
    confirmed = {**body, "no_dispute_or_payment_plan": True}
    assert client.post(f"{url}/approve", json=body, headers=LEAD).status_code == 422
    denied = {**body, "no_dispute_or_payment_plan": False}
    assert client.post(f"{url}/approve", json=denied, headers=LEAD).status_code == 422
    assert client.post(f"{url}/approve", json=confirmed).status_code == 401
    assert client.post(f"{url}/approve", json=confirmed, headers=CLERK).status_code == 403
    no_reason = {"as_of": as_of, "reason": " "}
    assert client.post(f"{url}/reject", json=no_reason, headers=LEAD).status_code == 422
    assert client.get("/api/outbox").json()["total_count"] == 0

    assert client.post(f"{url}/approve", json=confirmed, headers=LEAD).json()["status"] == (
        "approved"
    )
    assert client.get("/api/outbox").json()["total_count"] == 1
    assert client.get("/api/reminders", params={"status": "pending"}).json()["total_count"] == 0
    assert client.get("/api/reminders", params={"invoice_number": "INV-1"}).json()["items"]
    assert [e["action"] for e in client.get(url).json()["history"]] == ["created", "approved"]


def test_assistant_can_only_draft(session: Session, invoice: Invoice) -> None:
    model = FakeModel(
        call("draft_reminder", invoice_number="INV-1"),
        call("approve_reminder", invoice_number="INV-1"),
        ModelReply("The draft is waiting for approval."),
    )
    run, results = ask(session, model, "Remind INV-1", late(10), 30, "clerk")
    assert run.status == "completed"
    assert "Nothing was sent" in model.received[1][-1]["content"]
    assert "Unknown tool" in model.received[2][-1]["content"]
    assert results[0]["result"]["status"] == "pending"
    reminder = reminders.list_reminders(session).items[0]
    assert reminder.agent_run_id == run.id
    assert reminders.get_reminder(session, reminder.id).history[0].details["drafted_by"] == (
        "assistant"
    )
    assert outbox_count(session) == 0
    assert list(TOOLS["draft_reminder"].args_model.model_fields) == ["invoice_number"]


def test_assistant_needs_a_role_to_draft(session: Session, invoice: Invoice) -> None:
    model = FakeModel(call("draft_reminder", invoice_number="INV-1"), ModelReply("Not possible."))
    ask(session, model, "Remind INV-1", late(10), 30)
    assert "choose a demo role" in model.received[1][-1]["content"]
    assert reminders.list_reminders(session).total_count == 0


def test_a_closed_connection_ends_the_run(session: Session, invoice: Invoice) -> None:
    model = FakeModel(call("get_billing_summary"), ModelReply("Done."))
    events = ask_stepwise(session, model, "question", late(10), 30)
    next(events)
    events.close()  # type: ignore[attr-defined]  # what the server does when the browser leaves
    run = session.scalars(select(AgentRun)).one()
    session.refresh(run)
    assert (run.status, run.error) == ("failed", "The connection was closed.")
    assert run.duration_ms is not None


def test_runs_of_a_stopped_backend_are_closed(session: Session) -> None:
    now = session.scalars(select(func.now())).one()
    for minutes in (1, 10):
        created = now - timedelta(minutes=minutes)
        session.add(AgentRun(question=str(minutes), as_of=DUE, model="fake", created_at=created))
    session.commit()
    ask(session, FakeModel(ModelReply("Hello.")), "new", DUE, 180)
    session.expire_all()
    found = {run.question: run.status for run in session.scalars(select(AgentRun))}
    assert found == {"1": "running", "10": "failed", "new": "completed"}


@pytest.fixture
def committed_invoice(engine: Engine) -> Iterator[None]:
    """Real commits, because separate connections cannot see an open transaction."""
    with Session(engine) as session, session.begin():
        add_invoice(session)
    yield
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE audit_events DISABLE TRIGGER USER"))
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(delete(table))
        connection.execute(text("ALTER TABLE audit_events ENABLE TRIGGER USER"))


def test_simultaneous_requests(engine: Engine, committed_invoice: None) -> None:
    def in_parallel(action: Any) -> list[Any]:
        def work(_: int) -> Any:
            with Session(engine) as session:
                try:
                    return action(session).status
                except ReminderError as error:
                    return str(error)

        with ThreadPoolExecutor(5) as pool:
            return list(pool.map(work, range(5)))

    drafts = in_parallel(draft)
    assert drafts.count("pending") == 1
    assert sum("already waiting" in result for result in drafts) == 4

    with Session(engine) as session:
        reminder = reminders.list_reminders(session).items[0]
    assert in_parallel(lambda session: approve(session, reminder)) == ["approved"] * 5
    with Session(engine) as session:
        assert outbox_count(session) == 1
        approvals = select(func.count()).where(AuditEvent.action == "approved")
        assert session.scalar(approvals) == 1


def test_small_amounts_are_compared_in_eur(session: Session) -> None:
    invoice = add_invoice(session, total="10.50")
    invoice.currency = "USD"
    session.add(ExchangeRate(currency="USD", rate_date=DUE, rate_to_eur=Decimal("0.9")))
    session.flush()
    with pytest.raises(ReminderError, match="below 10 EUR"):
        draft(session)
