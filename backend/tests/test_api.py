"""API, seed data and migration tests, using the synthetic demo data."""

from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.models import Customer, ExchangeRate, Invoice, InvoiceLine, Payment
from app.seed import CUSTOMER_COUNT, DEMO_DATE, INVOICE_COUNT, seed

AS_OF = {"as_of": DEMO_DATE.isoformat()}


@pytest.fixture
def seeded(session: Session) -> Session:
    seed(session)
    return session


def test_models_match_migrations(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises if a model change has no migration


def test_seed_refuses_to_overwrite_data(seeded: Session) -> None:
    with pytest.raises(RuntimeError, match="already has data"):
        seed(seeded)
    seed(seeded, reset=True)
    assert seeded.scalar(select(func.count()).select_from(Customer)) == CUSTOMER_COUNT


def test_seeded_invoices_are_consistent(seeded: Session) -> None:
    line_sum = (
        select(func.sum(InvoiceLine.net_amount))
        .where(InvoiceLine.invoice_id == Invoice.id)
        .scalar_subquery()
    )
    paid_sum = (
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.invoice_id == Invoice.id, Payment.status == "completed")
        .scalar_subquery()
    )
    wrong = select(Invoice.invoice_number).where(
        (Invoice.net_amount.is_distinct_from(line_sum)) | (paid_sum > Invoice.total_amount)
    )
    assert seeded.scalars(wrong).all() == []


def test_all_reports_agree_on_the_outstanding_total(client: TestClient, seeded: Session) -> None:
    summary = client.get("/api/reports/summary", params=AS_OF).json()
    invoices = client.get("/api/invoices", params={**AS_OF, "limit": 200}).json()
    rest = client.get("/api/invoices", params={**AS_OF, "limit": 200, "offset": 200}).json()
    customers = client.get("/api/customers", params={**AS_OF, "limit": 200}).json()
    top = client.get("/api/reports/top-customers", params={**AS_OF, "limit": 200}).json()

    expected = Decimal(summary["outstanding_eur"])
    assert expected > 0
    all_invoices = invoices["items"] + rest["items"]
    assert invoices["total_count"] == len(all_invoices) == INVOICE_COUNT
    for rows in (all_invoices, customers["items"], top["items"], summary["by_currency"]):
        assert sum(Decimal(row["outstanding_eur"]) for row in rows) == expected
    assert sum(c["overdue_invoices"] for c in customers["items"]) == summary["overdue_invoices"]


def test_invoice_filters(client: TestClient, seeded: Session) -> None:
    params = {**AS_OF, "payment_status": "partially_paid", "min_days_overdue": 31}
    page = client.get("/api/invoices", params=params).json()
    assert page["total_count"] == len(page["items"]) > 0
    assert all(i["payment_status"] == "partially_paid" for i in page["items"])
    assert all(i["days_overdue"] >= 31 for i in page["items"])

    customer = page["items"][0]["customer_number"]
    page = client.get("/api/invoices", params={**AS_OF, "customer_number": customer}).json()
    assert {i["customer_number"] for i in page["items"]} == {customer}


def test_customer_search(client: TestClient, seeded: Session) -> None:
    def names(search: str) -> set[str]:
        params = {**AS_OF, "search": search, "limit": 200}
        return {c["name"] for c in client.get("/api/customers", params=params).json()["items"]}

    everyone = client.get("/api/customers", params={**AS_OF, "limit": 200}).json()["items"]
    expected = {c["name"] for c in everyone if "textiles" in c["name"].lower()}
    assert expected
    assert len(expected) < len(everyone)
    assert names("TEXTILES") == expected
    assert names(everyone[0]["customer_number"]) == {everyone[0]["name"]}
    assert names("no such customer") == set()

    params = {**AS_OF, "customer_search": "textiles", "limit": 200}
    invoices = client.get("/api/invoices", params=params).json()
    assert invoices["total_count"] == len(invoices["items"])
    assert {i["customer_name"] for i in invoices["items"]} <= expected
    assert invoices["items"]


def test_details(client: TestClient, seeded: Session) -> None:
    invoice = client.get("/api/invoices/INV-00001", params=AS_OF).json()
    assert invoice["lines"]
    assert isinstance(invoice["invoice"]["total_amount"], str)  # money is never a JSON float
    number = invoice["invoice"]["customer_number"]
    customer = client.get(f"/api/customers/{number}", params=AS_OF).json()
    total = sum(Decimal(b["outstanding_eur"]) for b in customer["by_currency"])
    assert total == Decimal(customer["customer"]["outstanding_eur"])


@pytest.mark.parametrize("path", ["/api/invoices/nope", "/api/customers/nope"])
def test_unknown_records_return_404(client: TestClient, path: str) -> None:
    assert client.get(path, params=AS_OF).status_code == 404


def test_invalid_input_returns_422(client: TestClient, seeded: Session) -> None:
    assert client.get("/api/invoices").status_code == 422  # as_of is required
    for bad in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"payment_status": "overdue"}):
        assert client.get("/api/invoices", params={**AS_OF, **bad}).status_code == 422


def test_missing_exchange_rate_returns_422(client: TestClient, session: Session) -> None:
    seed(session)
    session.execute(delete(ExchangeRate))
    response = client.get("/api/reports/summary", params=AS_OF)
    assert response.status_code == 422
    assert "No exchange rate" in response.json()["detail"]
