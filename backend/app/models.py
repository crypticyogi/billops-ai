"""Database tables.

Only facts are stored. Paid, partially paid and overdue depend on the date you
ask about, so app/services/billing.py derives them.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

Money = Numeric(14, 2)


class Base(DeclarativeBase):
    # Predictable constraint names, so later migrations can refer to them.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_number: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(2))


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'issued', 'void')", name="status"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency"),
        CheckConstraint("due_date >= issue_date", name="due_date"),
        CheckConstraint("net_amount >= 0 AND tax_amount >= 0", name="not_negative"),
        CheckConstraint("total_amount = net_amount + tax_amount", name="total"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3))
    issue_date: Mapped[date]
    due_date: Mapped[date]
    net_amount: Mapped[Decimal] = mapped_column(Money)
    tax_amount: Mapped[Decimal] = mapped_column(Money)
    total_amount: Mapped[Decimal] = mapped_column(Money)

    customer: Mapped[Customer] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(order_by="InvoiceLine.line_number")
    payments: Mapped[list["Payment"]] = relationship(order_by="Payment.payment_date, Payment.id")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (
        UniqueConstraint("invoice_id", "line_number"),
        CheckConstraint("quantity > 0 AND unit_price >= 0", name="not_negative"),
        CheckConstraint("net_amount = round(quantity * unit_price, 2)", name="net_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    line_number: Mapped[int]
    description: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    net_amount: Mapped[Decimal] = mapped_column(Money)


class Payment(Base):
    """A payment for one invoice, always in that invoice's currency."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'completed', 'failed')", name="status"),
        CheckConstraint("amount > 0", name="amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    payment_date: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(10))


class ExchangeRate(Base):
    """Value of one unit of a currency in EUR, valid from rate_date onwards."""

    __tablename__ = "exchange_rates"
    __table_args__ = (
        CheckConstraint("rate_to_eur > 0", name="rate"),
        CheckConstraint("currency ~ '^[A-Z]{3}$' AND currency <> 'EUR'", name="currency"),
    )

    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate_date: Mapped[date] = mapped_column(primary_key=True)
    rate_to_eur: Mapped[Decimal] = mapped_column(Numeric(18, 8))


class PolicySection(Base):
    """One section of a policy document, with the vector used to search by meaning."""

    __tablename__ = "policy_sections"
    __table_args__ = (UniqueConstraint("policy_id", "section_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_id: Mapped[str] = mapped_column(String(20))
    policy_title: Mapped[str] = mapped_column(String(200))
    section_number: Mapped[int]
    heading: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(384))

    @property
    def source(self) -> str:
        return f"{self.policy_id} §{self.section_number}"


class AgentRun(Base):
    """One question to the assistant and its outcome."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'completed', 'failed')", name="status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    question: Mapped[str] = mapped_column(Text)
    as_of: Mapped[date]
    model: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(10), default="running")
    answer: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    # Amounts in the answer that no tool returned. Null while the run is not completed.
    unverified_amounts: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    # Policy sections the model was given, and cited sources it was not given.
    sources: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    unverified_sources: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    duration_ms: Mapped[int | None]

    steps: Mapped[list["AgentStep"]] = relationship(order_by="AgentStep.step_number")


class AgentStep(Base):
    """One model call or tool call within a run."""

    __tablename__ = "agent_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_number"),
        CheckConstraint("kind IN ('model', 'tool')", name="kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_runs.id"))
    step_number: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(100))
    input: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int]


class Reminder(Base):
    """A payment reminder for one invoice, with the exact text that a person decides on.

    The invoice number is stored as text, not as a foreign key, so this history survives
    when the demo billing data is loaded again.
    """

    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint("level IN ('first', 'second', 'final')", name="level"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'outdated')", name="status"),
        # At most one open draft per invoice, and each level is approved only once.
        Index(
            "uq_reminders_pending",
            "invoice_number",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "uq_reminders_approved",
            "invoice_number",
            "level",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    invoice_number: Mapped[str] = mapped_column(String(20))
    customer_number: Mapped[str] = mapped_column(String(20))
    customer_name: Mapped[str] = mapped_column(String(200))
    level: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    as_of: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    outstanding_amount: Mapped[Decimal] = mapped_column(Money)
    recipient: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    agent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_runs.id"))


class OutboxMessage(Base):
    """An approved reminder. This is a simulation: nothing reads this table to send email."""

    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Unique, so a reminder can never be in the outbox twice.
    reminder_id: Mapped[UUID] = mapped_column(ForeignKey("reminders.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    recipient: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)


class AuditEvent(Base):
    """Who did what, and when. A database trigger refuses to change or delete entries."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reminder_id: Mapped[UUID] = mapped_column(ForeignKey("reminders.id"), index=True)
    action: Mapped[str] = mapped_column(String(10))
    role: Mapped[str] = mapped_column(String(20))
    as_of: Mapped[date]  # the date used for balances. created_at is the real time.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
