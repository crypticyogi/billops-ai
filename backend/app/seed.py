"""Fill the database with synthetic demo data.

    uv run python -m app.seed           only works on an empty database
    uv run python -m app.seed --reset   deletes all billing data first

Everything is invented. The fixed random seed gives the same data on every run.
"""

import argparse
import random
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import build_engine
from app.models import Base, Customer, ExchangeRate, Invoice, InvoiceLine, Payment

# The data ends here. Use this as the as_of date in demos.
DEMO_DATE = date(2026, 12, 15)
FIRST_DATE = date(2025, 12, 15)
CUSTOMER_COUNT = 40
INVOICE_COUNT = 400

CENT = Decimal("0.01")
# Country: (currency, legal form)
COUNTRIES = {
    "DE": ("EUR", "GmbH"),
    "AT": ("EUR", "GmbH"),
    "FR": ("EUR", "SAS"),
    "NL": ("EUR", "B.V."),
    "US": ("USD", "Inc."),
    "GB": ("GBP", "Ltd"),
    "CH": ("CHF", "AG"),
}
BASE_RATES = {"USD": Decimal("0.90"), "GBP": Decimal("1.16"), "CHF": Decimal("1.05")}
NAMES = [
    "Alder",
    "Birch",
    "Cedar",
    "Dune",
    "Ember",
    "Fjord",
    "Granite",
    "Harbour",
    "Iris",
    "Juniper",
]
SECTORS = ["Logistics", "Foods", "Machinery", "Textiles"]
PRODUCTS = [
    ("Consulting hours", "95.00"),
    ("Software licence", "1200.00"),
    ("Support package", "450.00"),
    ("Training day", "890.00"),
    ("Hardware maintenance", "275.50"),
    ("Data storage (TB)", "38.75"),
]


def build_demo_data() -> list[Base]:
    rng = random.Random(42)
    customers = _build_customers(rng)
    invoices = [_build_invoice(rng, n, rng.choice(customers)) for n in range(1, INVOICE_COUNT + 1)]
    return [*_build_rates(rng), *customers, *invoices]


def _build_rates(rng: random.Random) -> list[ExchangeRate]:
    """One invented rate per currency and month, within 3 % of the base rate."""
    months = [date(2025, 12, 1), *(date(2026, month, 1) for month in range(1, 13))]
    return [
        ExchangeRate(
            currency=currency,
            rate_date=month,
            rate_to_eur=(base * (1 + Decimal(rng.randint(-30, 30)) / 1000)).quantize(
                Decimal("0.0001")
            ),
        )
        for currency, base in BASE_RATES.items()
        for month in months
    ]


def _build_customers(rng: random.Random) -> list[Customer]:
    names = [f"{name} {sector}" for name in NAMES for sector in SECTORS]
    rng.shuffle(names)
    countries = ["DE", "DE", "DE", *COUNTRIES]  # more German customers than others
    customers = []
    for number, name in enumerate(names[:CUSTOMER_COUNT], start=1):
        country = rng.choice(countries)
        customers.append(
            Customer(
                customer_number=f"C-{number:04d}",
                name=f"{name} {COUNTRIES[country][1]}",
                email=f"billing@{name.lower().replace(' ', '-')}.example",
                country=country,
            )
        )
    return customers


def _build_invoice(rng: random.Random, number: int, customer: Customer) -> Invoice:
    issue_date = FIRST_DATE + timedelta(days=rng.randint(0, (DEMO_DATE - FIRST_DATE).days))
    lines = []
    for line_number, (product, price) in enumerate(
        rng.sample(PRODUCTS, rng.randint(1, 4)), start=1
    ):
        quantity, unit_price = Decimal(rng.randint(1, 20)), Decimal(price)
        lines.append(
            InvoiceLine(
                line_number=line_number,
                description=product,
                quantity=quantity,
                unit_price=unit_price,
                net_amount=(quantity * unit_price).quantize(CENT, ROUND_HALF_UP),
            )
        )
    net = sum((line.net_amount for line in lines), Decimal(0))
    # Simplified: 19 % German VAT for domestic customers, none for foreign ones.
    tax_rate = Decimal("0.19") if customer.country == "DE" else Decimal(0)
    tax = (net * tax_rate).quantize(CENT, ROUND_HALF_UP)

    recent = issue_date > DEMO_DATE - timedelta(days=14)
    status = "draft" if recent and rng.random() < 0.4 else "issued"
    if rng.random() < 0.03:
        status = "void"
    invoice = Invoice(
        invoice_number=f"INV-{number:05d}",
        customer=customer,
        status=status,
        currency=COUNTRIES[customer.country][0],
        issue_date=issue_date,
        due_date=issue_date + timedelta(days=rng.choice([14, 30, 60])),
        net_amount=net,
        tax_amount=tax,
        total_amount=net + tax,
        lines=lines,
    )
    if status == "issued":
        invoice.payments = _build_payments(rng, invoice)
    return invoice


def _build_payments(rng: random.Random, invoice: Invoice) -> list[Payment]:
    total = invoice.total_amount
    paid_on = invoice.due_date + timedelta(days=rng.randint(-10, 45))
    kind = rng.random()
    if kind < 0.70:  # paid in full
        planned = [(paid_on, total, "completed")]
    elif kind < 0.80:  # paid in two parts
        first = (total * Decimal("0.4")).quantize(CENT, ROUND_HALF_UP)
        second_date = paid_on + timedelta(days=20)
        planned = [(paid_on, first, "completed"), (second_date, total - first, "completed")]
    elif kind < 0.88:  # only partly paid
        part = (total * Decimal("0.5")).quantize(CENT, ROUND_HALF_UP)
        planned = [(paid_on, part, "completed")]
    elif kind < 0.92:  # the payment failed, so the invoice is still open
        planned = [(paid_on, total, "failed")]
    else:  # never paid
        planned = []
    payments = [
        Payment(payment_date=d, amount=a, status=s) for d, a, s in planned if d <= DEMO_DATE
    ]
    # Very recent payments may not have cleared yet.
    for payment in payments:
        if payment.status == "completed" and payment.payment_date > DEMO_DATE - timedelta(days=3):
            payment.status = "pending"
    return payments


def seed(session: Session, *, reset: bool = False) -> int:
    """Insert the demo data and return the number of invoices. The caller commits."""
    if reset:
        for model in (Payment, InvoiceLine, Invoice, ExchangeRate, Customer):
            session.execute(delete(model))
    elif session.scalar(select(Customer.id).limit(1)) is not None:
        raise RuntimeError("The database already has data. Use --reset to replace it.")
    session.add_all(build_demo_data())
    session.flush()
    return INVOICE_COUNT


def main() -> None:
    parser = argparse.ArgumentParser(description="Load synthetic demo data")
    parser.add_argument("--reset", action="store_true", help="delete all billing data first")
    args = parser.parse_args()
    engine = build_engine(Settings())
    with Session(engine) as session, session.begin():
        try:
            count = seed(session, reset=args.reset)
        except RuntimeError as error:
            sys.exit(str(error))
    engine.dispose()
    print(f"Loaded {CUSTOMER_COUNT} customers and {count} invoices. Demo date: {DEMO_DATE}")


if __name__ == "__main__":
    main()
