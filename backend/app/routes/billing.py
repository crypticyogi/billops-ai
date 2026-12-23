"""Read-only billing endpoints. All rules live in app/services/billing.py."""

from collections.abc import Iterator
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app import schemas
from app.services import billing

router = APIRouter(prefix="/api", tags=["billing"])


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]
AsOf = Annotated[date, Query(description="Calculate balances as of this date (YYYY-MM-DD)")]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]
MinDaysOverdue = Annotated[
    int, Query(ge=0, le=36500, description='Inclusive: use 31 for "more than 30 days"')
]
CustomerSearch = Annotated[
    str | None,
    Query(min_length=1, max_length=200, description="Part of the name, or the exact number"),
]


@router.get("/invoices")
def list_invoices(
    session: DbSession,
    as_of: AsOf,
    customer_number: str | None = None,
    customer_search: CustomerSearch = None,
    payment_status: schemas.PaymentStatus | None = None,
    min_days_overdue: MinDaysOverdue = 0,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.InvoicePage:
    return billing.list_invoices(
        session,
        as_of,
        customer_number=customer_number,
        customer_search=customer_search,
        payment_status=payment_status,
        min_days_overdue=min_days_overdue,
        limit=limit,
        offset=offset,
    )


@router.get("/invoices/{invoice_number}")
def get_invoice(session: DbSession, invoice_number: str, as_of: AsOf) -> schemas.InvoiceDetail:
    return billing.get_invoice(session, invoice_number, as_of)


@router.get("/customers")
def list_customers(
    session: DbSession,
    as_of: AsOf,
    search: CustomerSearch = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> schemas.CustomerPage:
    return billing.list_customers(session, as_of, search=search, limit=limit, offset=offset)


@router.get("/customers/{customer_number}")
def get_customer(session: DbSession, customer_number: str, as_of: AsOf) -> schemas.CustomerDetail:
    return billing.get_customer(session, customer_number, as_of)


@router.get("/reports/summary")
def get_summary(session: DbSession, as_of: AsOf) -> schemas.BillingSummary:
    return billing.get_summary(session, as_of)


@router.get("/reports/top-customers")
def get_top_customers(
    session: DbSession, as_of: AsOf, min_days_overdue: MinDaysOverdue = 0, limit: Limit = 5
) -> schemas.TopCustomers:
    return billing.get_top_customers_by_outstanding_balance(
        session, as_of, min_days_overdue=min_days_overdue, limit=limit
    )
