"""Tools the model may use. Each one validates its arguments and calls the billing service.

All tools are read-only. The model cannot choose the as_of date: the backend passes it in.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.embeddings import get_embedder
from app.services import billing
from app.services.policies import search_policies


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


MinDaysOverdue = Annotated[
    int,
    Field(
        ge=0,
        le=36500,
        description="Inclusive. 0 = also not overdue, 1 = all overdue, 31 = more than 30 days.",
    ),
]


class NoArgs(Args):
    pass


class TopCustomersArgs(Args):
    min_days_overdue: MinDaysOverdue = 0
    limit: int = Field(default=5, ge=1, le=20)


class FindInvoicesArgs(Args):
    customer: str = Field(
        default="",
        max_length=200,
        description="Name, part of a name, or number. Empty = all customers.",
    )
    payment_status: Literal["any", "unpaid", "partially_paid", "paid"] = "any"
    min_days_overdue: MinDaysOverdue = 0
    limit: int = Field(default=10, ge=1, le=50)


class GetInvoiceArgs(Args):
    invoice_number: str = Field(max_length=20, description="For example INV-00001")


class FindCustomersArgs(Args):
    customer: str = Field(
        min_length=1,
        max_length=200,
        description="Name, part of a name, or number",
    )


class SearchPoliciesArgs(Args):
    question: str = Field(min_length=3, max_length=300)


def _top_customers(session: Session, as_of: date, args: TopCustomersArgs) -> BaseModel:
    return billing.get_top_customers_by_outstanding_balance(
        session, as_of, min_days_overdue=args.min_days_overdue, limit=args.limit
    )


def _find_invoices(session: Session, as_of: date, args: FindInvoicesArgs) -> BaseModel:
    return billing.list_invoices(
        session,
        as_of,
        customer_search=args.customer or None,
        payment_status=None if args.payment_status == "any" else args.payment_status,
        min_days_overdue=args.min_days_overdue,
        limit=args.limit,
    )


def _compact(schema: dict[str, Any]) -> dict[str, Any]:
    """Drop generated titles. The model reads every word, and reading is slow."""
    schema.pop("title", None)
    for field in schema.get("properties", {}).values():
        field.pop("title", None)
    return schema


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[Args]
    run: Callable[[Session, date, Any], BaseModel]

    def definition(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": _compact(self.args_model.model_json_schema()),
            },
        }


TOOLS = {
    tool.name: tool
    for tool in (
        Tool(
            "get_billing_summary",
            "Totals for all customers: open, overdue, by currency, and aging report.",
            NoArgs,
            lambda session, as_of, _: billing.get_summary(session, as_of),
        ),
        Tool(
            "get_top_customers_by_outstanding_balance",
            "Rank customers by how much they owe, highest first.",
            TopCustomersArgs,
            _top_customers,
        ),
        Tool(
            "find_invoices",
            "List and count invoices by customer, payment status or days overdue.",
            FindInvoicesArgs,
            _find_invoices,
        ),
        Tool(
            "get_invoice",
            "One invoice: due date, balance, products and payments.",
            GetInvoiceArgs,
            lambda session, as_of, args: billing.get_invoice(session, args.invoice_number, as_of),
        ),
        Tool(
            "find_customers",
            "Look up a customer: country and balance.",
            FindCustomersArgs,
            lambda session, as_of, args: billing.list_customers(
                session, as_of, search=args.customer, limit=10
            ),
        ),
        Tool(
            "search_policies",
            "Company rules: payment terms, reminders, fees, disputes, refunds, approvals, limits.",
            SearchPoliciesArgs,
            lambda session, _, args: search_policies(session, get_embedder(), args.question),
        ),
    )
}
