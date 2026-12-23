"""Results returned by the billing service, the API and, later, the agent tools.

Decimals become strings in JSON, so no client rounds money through a float.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

PaymentStatus = Literal["unpaid", "partially_paid", "paid"]


class InvoiceSummary(BaseModel):
    invoice_number: str
    customer_number: str
    customer_name: str
    status: Literal["draft", "issued", "void"]
    payment_status: PaymentStatus | None  # None for draft and void invoices
    issue_date: date
    due_date: date
    days_overdue: int
    currency: str
    total_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    outstanding_eur: Decimal


class InvoicePage(BaseModel):
    as_of: date
    total_count: int
    total_outstanding_eur: Decimal  # all matching invoices, not only this page
    items: list[InvoiceSummary]


class LineItem(BaseModel):
    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    net_amount: Decimal


class PaymentItem(BaseModel):
    payment_date: date
    amount: Decimal
    status: Literal["pending", "completed", "failed"]


class InvoiceDetail(BaseModel):
    as_of: date
    invoice: InvoiceSummary
    net_amount: Decimal
    tax_amount: Decimal
    lines: list[LineItem]
    payments: list[PaymentItem]


class CustomerBalance(BaseModel):
    customer_number: str
    name: str
    country: str
    open_invoices: int
    overdue_invoices: int
    outstanding_eur: Decimal
    overdue_eur: Decimal


class CustomerPage(BaseModel):
    as_of: date
    total_count: int
    items: list[CustomerBalance]


class CurrencyBalance(BaseModel):
    currency: str
    outstanding_amount: Decimal
    outstanding_eur: Decimal


class CustomerDetail(BaseModel):
    as_of: date
    customer: CustomerBalance
    email: str
    by_currency: list[CurrencyBalance]


class TopCustomer(BaseModel):
    customer_number: str
    name: str
    invoice_count: int
    outstanding_eur: Decimal
    max_days_overdue: int


class TopCustomers(BaseModel):
    as_of: date
    min_days_overdue: int
    items: list[TopCustomer]


class AgingBucket(BaseModel):
    bucket: Literal["not_due", "1-30", "31-60", "61-90", "over_90"]
    invoice_count: int
    outstanding_eur: Decimal


class BillingSummary(BaseModel):
    as_of: date
    open_invoices: int
    overdue_invoices: int
    outstanding_eur: Decimal
    overdue_eur: Decimal
    by_currency: list[CurrencyBalance]
    aging: list[AgingBucket]
