"""Reminder endpoints. All rules live in app/services/reminders.py."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from app import schemas
from app.roles import CurrentRole
from app.routes.billing import DbSession, Limit, Offset
from app.services import reminders

router = APIRouter(prefix="/api", tags=["reminders"])


class NewReminder(BaseModel):
    invoice_number: str
    as_of: date


class Approval(BaseModel):
    as_of: date
    content_hash: str
    # Only true is accepted. The reviewer checks this by hand, the database cannot.
    no_dispute_or_payment_plan: Literal[True]


class Rejection(BaseModel):
    as_of: date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


@router.post("/reminders", status_code=201)
def create_reminder(session: DbSession, role: CurrentRole, body: NewReminder) -> schemas.Reminder:
    return reminders.create_draft(session, body.invoice_number, body.as_of, role)


@router.get("/reminders")
def list_reminders(
    session: DbSession,
    status: schemas.ReminderStatus | None = None,
    invoice_number: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.ReminderPage:
    return reminders.list_reminders(
        session, status=status, invoice_number=invoice_number, limit=limit, offset=offset
    )


@router.get("/reminders/{reminder_id}")
def get_reminder(session: DbSession, reminder_id: UUID) -> schemas.ReminderDetail:
    return reminders.get_reminder(session, reminder_id)


@router.post("/reminders/{reminder_id}/approve")
def approve_reminder(
    session: DbSession, role: CurrentRole, reminder_id: UUID, body: Approval
) -> schemas.Reminder:
    return reminders.approve(session, reminder_id, body.as_of, role, body.content_hash)


@router.post("/reminders/{reminder_id}/reject")
def reject_reminder(
    session: DbSession, role: CurrentRole, reminder_id: UUID, body: Rejection
) -> schemas.Reminder:
    return reminders.reject(session, reminder_id, body.as_of, role, body.reason)


@router.get("/outbox")
def list_outbox(session: DbSession, limit: Limit = 50, offset: Offset = 0) -> schemas.OutboxPage:
    return reminders.list_outbox(session, limit=limit, offset=offset)
