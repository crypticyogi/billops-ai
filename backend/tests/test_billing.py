"""Billing rules, checked against small examples with hand-calculated results."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Customer, ExchangeRate, Invoice, InvoiceLine, Payment
from app.services import billing

AS_OF = date(2026, 6, 30)


def add_customer(session: Session, number: str = "C-1") -> Customer:
    customer = Customer(
        customer_number=number, name=f"Test {number}", email="a@test.example", country="DE"
    )
    session.add(customer)
    session.flush()
    return customer


def add_invoice(
    session: Session,
    customer: Customer,
    number: str,
    total: str,
    *,
    due: date = date(2026, 6, 1),
    issued: date = date(2026, 1, 1),
    currency: str = "EUR",
    status: str = "issued",
    payments: list[tuple[date, str, str]] | None = None,
) -> Invoice:
    invoice = Invoice(
        invoice_number=number,
        customer=customer,
        status=status,
        currency=currency,
        issue_date=issued,
        due_date=due,
        net_amount=Decimal(total),
        tax_amount=Decimal(0),
        total_amount=Decimal(total),
        payments=[
            Payment(payment_date=day, amount=Decimal(amount), status=state)
            for day, amount, state in payments or []
        ],
    )
    session.add(invoice)
    session.flush()
    return invoice


def test_only_completed_payments_reduce_the_balance(session: Session) -> None:
    add_invoice(
        session,
        add_customer(session),
        "I-1",
        "100.00",
        payments=[
            (date(2026, 5, 1), "30.10", "completed"),
            (date(2026, 5, 2), "20.00", "pending"),
            (date(2026, 5, 3), "50.00", "failed"),
        ],
    )
    invoice = billing.get_invoice(session, "I-1", AS_OF).invoice
    assert invoice.paid_amount == Decimal("30.10")
    assert invoice.outstanding_amount == Decimal("69.90")
    assert invoice.payment_status == "partially_paid"
    assert invoice.days_overdue == 29  # partially paid and overdue at the same time


def test_result_depends_on_the_as_of_date(session: Session) -> None:
    add_invoice(
        session,
        add_customer(session),
        "I-1",
        "100.00",
        payments=[(date(2026, 6, 10), "100.00", "completed")],
    )
    before = billing.get_invoice(session, "I-1", date(2026, 6, 9)).invoice
    assert (before.payment_status, before.days_overdue) == ("unpaid", 8)
    after = billing.get_invoice(session, "I-1", date(2026, 6, 10)).invoice
    assert (after.payment_status, after.days_overdue) == ("paid", 0)
    with pytest.raises(billing.NotFoundError):  # not issued yet
        billing.get_invoice(session, "I-1", date(2025, 12, 31))


@pytest.mark.parametrize(("due", "expected"), [(date(2026, 6, 30), 0), (date(2026, 6, 29), 1)])
def test_invoice_is_not_overdue_on_its_due_date(session: Session, due: date, expected: int) -> None:
    add_invoice(session, add_customer(session), "I-1", "10.00", due=due)
    assert billing.get_invoice(session, "I-1", AS_OF).invoice.days_overdue == expected


@pytest.mark.parametrize("status", ["draft", "void"])
def test_draft_and_void_invoices_have_no_balance(session: Session, status: str) -> None:
    add_invoice(session, add_customer(session), "I-1", "100.00", status=status)
    invoice = billing.get_invoice(session, "I-1", AS_OF).invoice
    assert invoice.payment_status is None
    assert invoice.outstanding_amount == 0
    assert invoice.days_overdue == 0
    assert billing.get_summary(session, AS_OF).open_invoices == 0


def test_currencies_are_converted_with_the_latest_valid_rate(session: Session) -> None:
    for day, rate in [
        (date(2026, 5, 1), "0.80"),
        (date(2026, 6, 1), "0.90"),
        (date(2026, 7, 1), "0.50"),
    ]:
        session.add(ExchangeRate(currency="USD", rate_date=day, rate_to_eur=Decimal(rate)))
    customer = add_customer(session)
    add_invoice(session, customer, "I-1", "100.00")
    add_invoice(session, customer, "I-2", "100.05", currency="USD")

    summary = billing.get_summary(session, AS_OF)
    # 100.05 * 0.90 = 90.045, rounded half up to 90.05
    assert summary.outstanding_eur == Decimal("190.05")
    assert [(b.currency, b.outstanding_amount, b.outstanding_eur) for b in summary.by_currency] == [
        ("EUR", Decimal("100.00"), Decimal("100.00")),
        ("USD", Decimal("100.05"), Decimal("90.05")),
    ]


def test_missing_exchange_rate_is_an_error(session: Session) -> None:
    add_invoice(session, add_customer(session), "I-1", "100.00", currency="USD")
    with pytest.raises(billing.MissingExchangeRateError, match="USD"):
        billing.get_summary(session, AS_OF)


def test_top_customers_counts_only_sufficiently_overdue_invoices(session: Session) -> None:
    first, second, third = (add_customer(session, f"C-{n}") for n in (1, 2, 3))
    add_invoice(session, first, "I-1", "50.00", due=date(2026, 5, 30))  # 31 days
    add_invoice(session, first, "I-2", "900.00", due=date(2026, 5, 31))  # 30 days, too recent
    add_invoice(session, second, "I-3", "70.00", due=date(2026, 4, 1))
    add_invoice(session, third, "I-4", "999.00", due=date(2026, 7, 31))  # not due

    top = billing.get_top_customers_by_outstanding_balance(session, AS_OF, min_days_overdue=31)
    assert [(c.customer_number, c.outstanding_eur) for c in top.items] == [
        ("C-2", Decimal("70.00")),
        ("C-1", Decimal("50.00")),
    ]
    everyone = billing.get_top_customers_by_outstanding_balance(session, AS_OF, limit=1)
    assert [c.customer_number for c in everyone.items] == ["C-3"]


def test_overpaid_invoice_is_a_credit_not_an_open_invoice(session: Session) -> None:
    customer = add_customer(session)
    paid = [(date(2026, 5, 1), "120.00", "completed")]
    add_invoice(session, customer, "I-1", "100.00", payments=paid)
    add_invoice(session, customer, "I-2", "50.00")
    summary = billing.get_summary(session, AS_OF)
    balance = billing.get_customer(session, "C-1", AS_OF).customer
    assert summary.open_invoices == balance.open_invoices == 1
    assert summary.outstanding_eur == balance.outstanding_eur == Decimal("30.00")


def test_aging_bucket_boundaries(session: Session) -> None:
    customer = add_customer(session)
    for days in (0, 1, 30, 31, 60, 61, 90, 91):
        due = date.fromordinal(AS_OF.toordinal() - days)
        add_invoice(session, customer, f"I-{days}", "1.00", due=due)
    summary = billing.get_summary(session, AS_OF)
    assert [(b.bucket, b.invoice_count) for b in summary.aging] == [
        ("not_due", 1),
        ("1-30", 2),
        ("31-60", 2),
        ("61-90", 2),
        ("over_90", 1),
    ]
    assert summary.overdue_invoices == 7
    assert summary.overdue_eur == Decimal("7.00")


def test_database_rejects_a_total_that_does_not_add_up(session: Session) -> None:
    invoice = add_invoice(session, add_customer(session), "I-1", "100.00")
    invoice.total_amount = Decimal("99.99")
    with pytest.raises(IntegrityError, match="ck_invoices_total"):
        session.flush()


def test_database_rejects_a_wrong_line_amount(session: Session) -> None:
    invoice = add_invoice(session, add_customer(session), "I-1", "100.00")
    invoice.lines.append(
        InvoiceLine(
            line_number=1,
            description="Hours",
            quantity=Decimal("1.5"),
            unit_price=Decimal("10.00"),
            net_amount=Decimal("10.00"),
        )
    )
    with pytest.raises(IntegrityError, match="ck_invoice_lines_net_amount"):
        session.flush()
