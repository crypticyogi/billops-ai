"""Payment reminders: drafting, human approval, simulated outbox and audit log.

Rules:
- POL-02 decides the level: first from 7 days overdue, second from 21, final from 45.
  Nothing is sent below 10 EUR. A level is not repeated, and never goes back.
- The text comes from a template with figures from the billing service, not from a model.
- Both roles decide on first and second reminders, only the team lead on final notices.
- Before an approval, everything is checked again. If the invoice has changed, the draft
  becomes outdated and a new one is needed.
- Disputes and payment plans are not stored, so the reviewer has to confirm them by hand.

Every function that writes locks the invoice row first and commits once. Two requests
for one invoice therefore run one after the other, and the decision, the outbox entry
and the audit entry are saved together or not at all.
"""

import hashlib
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas
from app.models import AuditEvent, Customer, Invoice, OutboxMessage, Reminder
from app.roles import Role
from app.services import billing
from app.services.billing import NotFoundError

LEVELS: tuple[schemas.ReminderLevel, ...] = ("first", "second", "final")
MIN_DAYS_OVERDUE = {"first": 7, "second": 21, "final": 45}
MIN_AMOUNT_EUR = Decimal(10)
APPROVERS: dict[str, tuple[Role, ...]] = {
    "first": ("clerk", "team_lead"),
    "second": ("clerk", "team_lead"),
    "final": ("team_lead",),
}
MANUAL_CONFIRMATION = (
    "The reviewer confirmed that there is no active dispute or payment plan. "
    "This was checked by hand, not by the system."
)
BANK_DETAILS = "Example Bank, IBAN DE00 0000 0000 0000 0000 00 (invented)"

_SUBJECTS = {
    "first": "Payment reminder for invoice {number}",
    "second": "Second payment reminder for invoice {number}",
    "final": "Final notice for invoice {number}",
}
_MESSAGES = {
    "first": "Perhaps you have overlooked this invoice. Please pay the open amount soon.",
    "second": "Please pay the open amount within 10 days of receiving this reminder. "
    "Late fees may apply.",
    "final": "This invoice is still open long after its due date. Please pay immediately. "
    "Otherwise we may pass the case to a collection agency.",
}
# No date of today and no number of days, so the text only changes if the facts change.
_BODY = """Dear {customer},

invoice {number} of {issue_date} was due on {due_date}.
Open amount: {amount} {currency}

{message}

Bank details: {bank}

If you have already paid, please ignore this message.

Kind regards
Billing team"""


class ReminderError(Exception):
    """The reminder cannot be created or decided. The message is safe to show."""


class NotAllowedError(Exception):
    """The role may not make this decision."""


def create_draft(
    session: Session,
    invoice_number: str,
    as_of: date,
    role: Role,
    agent_run_id: UUID | None = None,
) -> schemas.Reminder:
    """Create a pending reminder. Nothing is sent."""
    _lock_invoice(session, invoice_number)
    invoice, email = _load_invoice(session, invoice_number, as_of)
    level = _required_level(session, invoice)

    pending = session.scalar(
        select(Reminder).where(
            Reminder.invoice_number == invoice_number, Reminder.status == "pending"
        )
    )
    if pending:
        reason = _why_outdated(session, pending, as_of) if as_of >= pending.as_of else None
        if reason is None:
            raise ReminderError(f"A reminder for {invoice_number} is already waiting for approval.")
        _close(session, pending, "outdated", role, as_of, {"reason": reason})
        session.flush()  # frees the place for the new draft

    subject, body = _write(level, invoice)
    reminder = Reminder(
        invoice_number=invoice.invoice_number,
        customer_number=invoice.customer_number,
        customer_name=invoice.customer_name,
        level=level,
        status="pending",
        as_of=as_of,
        currency=invoice.currency,
        outstanding_amount=invoice.outstanding_amount,
        recipient=email,
        subject=subject,
        body=body,
        content_hash=_hash(email, subject, body),
        agent_run_id=agent_run_id,
    )
    session.add(reminder)
    session.flush()
    details = {"level": level, "content_hash": reminder.content_hash}
    details["drafted_by"] = "assistant" if agent_run_id else "user"
    _audit(session, reminder, "created", role, as_of, details)
    session.commit()
    return _to_schema(reminder)


def approve(
    session: Session, reminder_id: UUID, as_of: date, role: Role, content_hash: str
) -> schemas.Reminder:
    """Approve a draft and put it into the simulated outbox.

    The API only calls this if the reviewer gave the manual confirmation. Repeating
    the request returns the same result and writes nothing.
    """
    reminder = _lock_reminder(session, reminder_id, role)
    if content_hash != reminder.content_hash:
        raise ReminderError("This is not the text that you reviewed. Reload the reminder.")
    if reminder.status == "approved":
        return _to_schema(reminder)
    _require_pending(reminder)
    if as_of < reminder.as_of:
        raise ReminderError(f"The date must not be before the date of the draft, {reminder.as_of}.")

    reason = _why_outdated(session, reminder, as_of)
    if reason is not None:
        _close(session, reminder, "outdated", role, as_of, {"reason": reason})
        session.commit()
        raise ReminderError(f"{reason} This draft is outdated and cannot be approved.")

    details = {
        "content_hash": reminder.content_hash,
        "outstanding_amount": str(reminder.outstanding_amount),
        "currency": reminder.currency,
        "manual_confirmation": MANUAL_CONFIRMATION,
    }
    _close(session, reminder, "approved", role, as_of, details)
    session.add(
        OutboxMessage(
            reminder_id=reminder.id,
            recipient=reminder.recipient,
            subject=reminder.subject,
            body=reminder.body,
        )
    )
    session.commit()
    return _to_schema(reminder)


def reject(
    session: Session, reminder_id: UUID, as_of: date, role: Role, reason: str
) -> schemas.Reminder:
    """Reject a draft. A new one can be created afterwards."""
    reminder = _lock_reminder(session, reminder_id, role)
    if reminder.status == "rejected":
        return _to_schema(reminder)
    _require_pending(reminder)
    _close(session, reminder, "rejected", role, as_of, {"reason": reason})
    session.commit()
    return _to_schema(reminder)


def list_reminders(
    session: Session,
    *,
    status: schemas.ReminderStatus | None = None,
    invoice_number: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> schemas.ReminderPage:
    query = select(Reminder)
    if status is not None:
        query = query.where(Reminder.status == status)
    if invoice_number is not None:
        query = query.where(Reminder.invoice_number == invoice_number)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(Reminder.created_at.desc(), Reminder.id).limit(limit).offset(offset)
    )
    return schemas.ReminderPage(total_count=total, items=[_to_schema(row) for row in rows])


def get_reminder(session: Session, reminder_id: UUID) -> schemas.ReminderDetail:
    reminder = _find(session, reminder_id)
    events = session.scalars(
        select(AuditEvent).where(AuditEvent.reminder_id == reminder_id).order_by(AuditEvent.id)
    )
    return schemas.ReminderDetail(
        reminder=_to_schema(reminder),
        history=[schemas.AuditEntry.model_validate(e, from_attributes=True) for e in events],
    )


def list_outbox(session: Session, *, limit: int = 50, offset: int = 0) -> schemas.OutboxPage:
    total = session.scalar(select(func.count()).select_from(OutboxMessage)) or 0
    rows = session.scalars(
        select(OutboxMessage).order_by(OutboxMessage.id.desc()).limit(limit).offset(offset)
    )
    items = [schemas.OutboxEntry.model_validate(row, from_attributes=True) for row in rows]
    return schemas.OutboxPage(total_count=total, items=items)


def _lock_invoice(session: Session, invoice_number: str) -> None:
    """Make other reminders and new payments for this invoice wait until we commit."""
    found = session.scalar(
        select(Invoice.id).where(Invoice.invoice_number == invoice_number).with_for_update()
    )
    if found is None:
        raise NotFoundError(f"Invoice {invoice_number} not found")


def _lock_reminder(session: Session, reminder_id: UUID, role: Role) -> Reminder:
    reminder = _find(session, reminder_id)
    if role not in APPROVERS[reminder.level]:
        raise NotAllowedError("Only the team lead can decide on a final notice.")
    _lock_invoice(session, reminder.invoice_number)
    # Read again: another request may have decided while we waited for the lock.
    session.refresh(reminder)
    return reminder


def _find(session: Session, reminder_id: UUID) -> Reminder:
    reminder = session.get(Reminder, reminder_id)
    if reminder is None:
        raise NotFoundError("Reminder not found")
    return reminder


def _load_invoice(
    session: Session, invoice_number: str, as_of: date
) -> tuple[schemas.InvoiceSummary, str]:
    invoice = billing.get_invoice(session, invoice_number, as_of).invoice
    email = session.scalars(
        select(Customer.email).where(Customer.customer_number == invoice.customer_number)
    ).one()
    return invoice, email


def _required_level(session: Session, invoice: schemas.InvoiceSummary) -> schemas.ReminderLevel:
    """The reminder that POL-02 asks for now. Raises ReminderError if there is none."""
    number = invoice.invoice_number
    if invoice.status != "issued":
        raise ReminderError(f"{number} is {invoice.status}, so it cannot be reminded.")
    if invoice.outstanding_amount <= 0:
        raise ReminderError(f"{number} is already paid.")
    if invoice.outstanding_eur < MIN_AMOUNT_EUR:
        raise ReminderError(f"The open amount of {number} is below 10 EUR (POL-02 §4).")
    reached = [level for level in LEVELS if invoice.days_overdue >= MIN_DAYS_OVERDUE[level]]
    if not reached:
        raise ReminderError(
            f"{number} is {invoice.days_overdue} days overdue. "
            "The first reminder is due after 7 days (POL-02 §1)."
        )
    level = reached[-1]
    approved = session.scalars(
        select(Reminder.level).where(
            Reminder.invoice_number == number, Reminder.status == "approved"
        )
    ).all()
    if any(LEVELS.index(done) >= LEVELS.index(level) for done in approved):
        raise ReminderError(
            f"The {level} reminder or a later one for {number} is already approved."
        )
    return level


def _why_outdated(session: Session, reminder: Reminder, as_of: date) -> str | None:
    """Compare a draft with the current data. None means that it is still correct."""
    if _hash(reminder.recipient, reminder.subject, reminder.body) != reminder.content_hash:
        return "The stored text was changed after it was drafted."
    try:
        invoice, email = _load_invoice(session, reminder.invoice_number, as_of)
        level = _required_level(session, invoice)
    except (ReminderError, NotFoundError) as error:
        return str(error)
    if level != reminder.level:
        return f"The invoice now needs the {level} reminder instead of the {reminder.level} one."
    if invoice.outstanding_amount != reminder.outstanding_amount:
        return "The outstanding balance has changed."
    # Also covers everything else in the text, such as the due date or the email address.
    if _hash(email, *_write(level, invoice)) != reminder.content_hash:
        return "The invoice or customer details have changed."
    return None


def _write(level: schemas.ReminderLevel, invoice: schemas.InvoiceSummary) -> tuple[str, str]:
    body = _BODY.format(
        customer=invoice.customer_name,
        number=invoice.invoice_number,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        amount=f"{invoice.outstanding_amount:,.2f}",
        currency=invoice.currency,
        message=_MESSAGES[level],
        bank=BANK_DETAILS,
    )
    return _SUBJECTS[level].format(number=invoice.invoice_number), body


def _hash(recipient: str, subject: str, body: str) -> str:
    """A fingerprint of the message. Any changed character gives a different one."""
    return hashlib.sha256("\n".join((recipient, subject, body)).encode()).hexdigest()


def _require_pending(reminder: Reminder) -> None:
    if reminder.status != "pending":
        raise ReminderError(f"This reminder is already {reminder.status}.")


def _close(
    session: Session,
    reminder: Reminder,
    status: schemas.ReminderStatus,
    role: Role,
    as_of: date,
    details: dict[str, Any],
) -> None:
    reminder.status = status
    _audit(session, reminder, status, role, as_of, details)


def _audit(
    session: Session,
    reminder: Reminder,
    action: str,
    role: Role,
    as_of: date,
    details: dict[str, Any],
) -> None:
    session.add(
        AuditEvent(reminder_id=reminder.id, action=action, role=role, as_of=as_of, details=details)
    )


def _to_schema(reminder: Reminder) -> schemas.Reminder:
    columns = {column.key: getattr(reminder, column.key) for column in Reminder.__table__.columns}
    return schemas.Reminder.model_validate({**columns, "allowed_roles": APPROVERS[reminder.level]})
