"""Billing rules and calculations. The API and the agent tools both call these functions.

Rules:
- Only issued invoices can have an outstanding balance.
- Outstanding balance = invoice total - completed payments made on or before as_of.
- An overpaid invoice has a negative balance. It is not open, but reduces the totals.
- An invoice is overdue if it has a balance and its due date is before as_of.
- Invoices dated after as_of are ignored. Draft and void are current states: the
  history of status changes is not stored, so they apply to every as_of date.
- EUR values use the latest exchange rate on or before as_of. Each invoice is
  converted and rounded to cents first, then summed, so all reports agree.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Date,
    Integer,
    Numeric,
    Subquery,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    type_coerce,
)
from sqlalchemy.orm import Session

from app import schemas
from app.models import Customer, ExchangeRate, Invoice, InvoiceLine, Payment

BASE_CURRENCY = "EUR"


class NotFoundError(Exception):
    """The requested customer or invoice does not exist on the given date."""


class MissingExchangeRateError(Exception):
    """An amount cannot be converted to EUR. Failing is safer than a wrong total."""


def _money(expression: Any) -> ColumnElement[Decimal]:
    # PostgreSQL rounds NUMERIC half away from zero, the usual commercial rounding.
    return cast(expression, Numeric(14, 2))


def _invoice_balances(session: Session, as_of: date) -> Subquery:
    """One row per invoice with its derived balance. Every other query builds on this."""
    _require_exchange_rates(session, as_of)

    payments = (
        select(Payment.invoice_id, func.sum(Payment.amount).label("paid"))
        .where(Payment.status == "completed", Payment.payment_date <= as_of)
        .group_by(Payment.invoice_id)
        .subquery()
    )
    latest_rate = (
        select(ExchangeRate.rate_to_eur)
        .where(ExchangeRate.currency == Invoice.currency, ExchangeRate.rate_date <= as_of)
        .order_by(ExchangeRate.rate_date.desc())
        .limit(1)
        .scalar_subquery()
    )
    rate = case((Invoice.currency == BASE_CURRENCY, 1), else_=latest_rate)

    paid = func.coalesce(payments.c.paid, 0)
    issued = Invoice.status == "issued"
    outstanding = case((issued, Invoice.total_amount - paid), else_=0)
    # In PostgreSQL, subtracting two dates gives a whole number of days.
    days_late = type_coerce(literal(as_of, Date) - Invoice.due_date, Integer)

    return (
        select(
            Invoice.id.label("invoice_id"),
            Invoice.customer_id,
            Invoice.invoice_number,
            Customer.customer_number,
            Customer.name.label("customer_name"),
            Invoice.status,
            case(
                (~issued, None),
                (outstanding <= 0, "paid"),
                (paid > 0, "partially_paid"),
                else_="unpaid",
            ).label("payment_status"),
            Invoice.issue_date,
            Invoice.due_date,
            case((and_(outstanding > 0, Invoice.due_date < as_of), days_late), else_=0).label(
                "days_overdue"
            ),
            Invoice.currency,
            Invoice.total_amount,
            _money(paid).label("paid_amount"),
            _money(outstanding).label("outstanding_amount"),
            _money(case((issued, outstanding * rate), else_=0)).label("outstanding_eur"),
        )
        .join(Customer, Customer.id == Invoice.customer_id)
        .outerjoin(payments, payments.c.invoice_id == Invoice.id)
        .where(Invoice.issue_date <= as_of)
        .subquery("balances")
    )


def _matches_customer(
    search: str, number: ColumnElement[str], name: ColumnElement[str]
) -> ColumnElement[bool]:
    """Exact customer number, or part of the name. Upper and lower case do not matter."""
    return or_(func.lower(number) == search.lower(), name.icontains(search, autoescape=True))


def _require_exchange_rates(session: Session, as_of: date) -> None:
    has_rate = (
        select(ExchangeRate.currency)
        .where(ExchangeRate.currency == Invoice.currency, ExchangeRate.rate_date <= as_of)
        .exists()
    )
    missing = session.scalars(
        select(Invoice.currency)
        .where(
            Invoice.status == "issued",
            Invoice.issue_date <= as_of,
            Invoice.currency != BASE_CURRENCY,
            ~has_rate,
        )
        .distinct()
        .order_by(Invoice.currency)
    ).all()
    if missing:
        raise MissingExchangeRateError(
            f"No exchange rate to {BASE_CURRENCY} on or before {as_of} for: {', '.join(missing)}"
        )


def list_invoices(
    session: Session,
    as_of: date,
    *,
    customer_number: str | None = None,
    customer_search: str | None = None,
    payment_status: schemas.PaymentStatus | None = None,
    min_days_overdue: int = 0,
    limit: int = 50,
    offset: int = 0,
) -> schemas.InvoicePage:
    balances = _invoice_balances(session, as_of)
    query = select(balances)
    if customer_number is not None:
        query = query.where(balances.c.customer_number == customer_number)
    if customer_search is not None:
        query = query.where(
            _matches_customer(customer_search, balances.c.customer_number, balances.c.customer_name)
        )
    if payment_status is not None:
        query = query.where(balances.c.payment_status == payment_status)
    if min_days_overdue > 0:
        query = query.where(balances.c.days_overdue >= min_days_overdue)

    matches = query.subquery()
    count, outstanding = session.execute(
        select(
            func.count(), _money(func.coalesce(func.sum(matches.c.outstanding_eur), 0))
        ).select_from(matches)
    ).one()
    rows = session.execute(
        query.order_by(balances.c.due_date, balances.c.invoice_number).limit(limit).offset(offset)
    )
    items = [schemas.InvoiceSummary(**row) for row in rows.mappings()]
    return schemas.InvoicePage(
        as_of=as_of, total_count=count, total_outstanding_eur=outstanding, items=items
    )


def get_invoice(session: Session, invoice_number: str, as_of: date) -> schemas.InvoiceDetail:
    balances = _invoice_balances(session, as_of)
    row = (
        session.execute(select(balances).where(balances.c.invoice_number == invoice_number))
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise NotFoundError(f"Invoice {invoice_number} not found on {as_of}")

    invoice = session.get_one(Invoice, row["invoice_id"])
    lines = session.scalars(
        select(InvoiceLine)
        .where(InvoiceLine.invoice_id == invoice.id)
        .order_by(InvoiceLine.line_number)
    )
    payments = session.scalars(
        select(Payment)
        .where(Payment.invoice_id == invoice.id, Payment.payment_date <= as_of)
        .order_by(Payment.payment_date, Payment.id)
    )
    return schemas.InvoiceDetail(
        as_of=as_of,
        invoice=schemas.InvoiceSummary(**row),
        net_amount=invoice.net_amount,
        tax_amount=invoice.tax_amount,
        lines=[schemas.LineItem.model_validate(line, from_attributes=True) for line in lines],
        payments=[schemas.PaymentItem.model_validate(p, from_attributes=True) for p in payments],
    )


def _customer_balances(session: Session, as_of: date) -> Subquery:
    balances = _invoice_balances(session, as_of)
    is_open = balances.c.outstanding_amount > 0
    is_overdue = balances.c.days_overdue > 0
    # Outer join: customers without invoices are listed with a zero balance.
    return (
        select(
            Customer.customer_number,
            Customer.name,
            Customer.country,
            func.count().filter(is_open).label("open_invoices"),
            func.count().filter(is_overdue).label("overdue_invoices"),
            _money(func.coalesce(func.sum(balances.c.outstanding_eur), 0)).label("outstanding_eur"),
            _money(func.coalesce(func.sum(balances.c.outstanding_eur).filter(is_overdue), 0)).label(
                "overdue_eur"
            ),
        )
        .outerjoin(balances, balances.c.customer_id == Customer.id)
        .group_by(Customer.id)
        .subquery("customer_balances")
    )


def list_customers(
    session: Session, as_of: date, *, search: str | None = None, limit: int = 50, offset: int = 0
) -> schemas.CustomerPage:
    customers = _customer_balances(session, as_of)
    query = select(customers)
    if search is not None:
        query = query.where(
            _matches_customer(search, customers.c.customer_number, customers.c.name)
        )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(query.order_by(customers.c.customer_number).limit(limit).offset(offset))
    items = [schemas.CustomerBalance(**row) for row in rows.mappings()]
    return schemas.CustomerPage(as_of=as_of, total_count=total, items=items)


def get_customer(session: Session, customer_number: str, as_of: date) -> schemas.CustomerDetail:
    customer = session.scalar(select(Customer).where(Customer.customer_number == customer_number))
    if customer is None:
        raise NotFoundError(f"Customer {customer_number} not found")
    customers = _customer_balances(session, as_of)
    row = (
        session.execute(select(customers).where(customers.c.customer_number == customer_number))
        .mappings()
        .one()
    )
    return schemas.CustomerDetail(
        as_of=as_of,
        customer=schemas.CustomerBalance(**row),
        email=customer.email,
        by_currency=_balances_by_currency(session, as_of, customer_number),
    )


def _balances_by_currency(
    session: Session, as_of: date, customer_number: str | None = None
) -> list[schemas.CurrencyBalance]:
    balances = _invoice_balances(session, as_of)
    query = (
        select(
            balances.c.currency,
            func.sum(balances.c.outstanding_amount).label("outstanding_amount"),
            func.sum(balances.c.outstanding_eur).label("outstanding_eur"),
        )
        .where(balances.c.outstanding_amount != 0)
        .group_by(balances.c.currency)
        .order_by(balances.c.currency)
    )
    if customer_number is not None:
        query = query.where(balances.c.customer_number == customer_number)
    return [schemas.CurrencyBalance(**row) for row in session.execute(query).mappings()]


def get_top_customers_by_outstanding_balance(
    session: Session, as_of: date, *, min_days_overdue: int = 0, limit: int = 5
) -> schemas.TopCustomers:
    """Rank customers by EUR balance.

    min_days_overdue is inclusive and limits which invoices count: "overdue by more
    than 30 days" is 31, and 0 includes invoices that are not overdue.
    """
    balances = _invoice_balances(session, as_of)
    total = func.sum(balances.c.outstanding_eur)
    rows = session.execute(
        select(
            balances.c.customer_number,
            balances.c.customer_name.label("name"),
            func.count().label("invoice_count"),
            total.label("outstanding_eur"),
            func.max(balances.c.days_overdue).label("max_days_overdue"),
        )
        .where(balances.c.outstanding_amount > 0, balances.c.days_overdue >= min_days_overdue)
        .group_by(balances.c.customer_number, balances.c.customer_name)
        .order_by(total.desc(), balances.c.customer_number)
        .limit(limit)
    )
    items = [schemas.TopCustomer(**row) for row in rows.mappings()]
    return schemas.TopCustomers(as_of=as_of, min_days_overdue=min_days_overdue, items=items)


def get_summary(session: Session, as_of: date) -> schemas.BillingSummary:
    balances = _invoice_balances(session, as_of)
    days = balances.c.days_overdue
    bucket = case(
        (days == 0, "not_due"),
        (days <= 30, "1-30"),
        (days <= 60, "31-60"),
        (days <= 90, "61-90"),
        else_="over_90",
    )
    rows = session.execute(
        select(
            bucket.label("bucket"),
            func.count().filter(balances.c.outstanding_amount > 0),
            func.sum(balances.c.outstanding_eur),
        )
        .where(balances.c.outstanding_amount != 0)
        .group_by("bucket")
    )
    found = {name: (count, amount) for name, count, amount in rows}
    empty = (0, Decimal("0.00"))
    # Always return all buckets, so clients do not have to handle missing ones.
    aging = [
        schemas.AgingBucket(
            bucket=name,
            invoice_count=found.get(name, empty)[0],
            outstanding_eur=found.get(name, empty)[1],
        )
        for name in ("not_due", "1-30", "31-60", "61-90", "over_90")
    ]
    overdue = aging[1:]
    zero = Decimal("0.00")
    return schemas.BillingSummary(
        as_of=as_of,
        open_invoices=sum(b.invoice_count for b in aging),
        overdue_invoices=sum(b.invoice_count for b in overdue),
        outstanding_eur=sum((b.outstanding_eur for b in aging), zero),
        overdue_eur=sum((b.outstanding_eur for b in overdue), zero),
        by_currency=_balances_by_currency(session, as_of),
        aging=aging,
    )
