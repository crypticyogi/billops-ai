# Architecture

This describes the target design. See [roadmap.md](roadmap.md) for what is built so far.

```mermaid
flowchart TD
    UI[React frontend] -->|HTTP and server-sent events| API[FastAPI routes]
    API --> SVC[Services: business rules and calculations]
    API --> AGENT[LangGraph agent]
    AGENT <--> LLM[Local LLM via Ollama]
    AGENT --> TOOLS[Typed tools]
    TOOLS --> SVC
    SVC --> DB[(PostgreSQL and pgvector)]
```

## Responsibilities

| Part | Job |
|---|---|
| Frontend | Displays data and sends requests. Holds no business rules or secrets |
| API routes | Validate input, check the user's role, call a service |
| Services | Balances, overdue logic, currency conversion, reports, approvals |
| Agent | The model picks a tool, the backend validates and runs it, and the result returns to the model |
| Tools | Thin, typed wrappers around services |
| PostgreSQL | Billing data, policy vectors, agent traces, approvals and outbox |

The dashboard and the agent call the same services, so they cannot disagree about a balance.

## Example: "Top five customers with invoices overdue by more than 30 days"

1. The browser posts the question and the backend creates an agent run.
2. The LLM requests a tool, such as `get_top_customers_by_outstanding_balance(as_of="2026-12-15", min_days_overdue=31, limit=5)`.
3. Pydantic validates the arguments, the service runs a parameterised query, and the call is logged.
4. The LLM receives the result and writes an explanation.
5. The UI shows that text beside a table built directly from the tool result.

## Data model

```mermaid
erDiagram
    CUSTOMER ||--o{ INVOICE : receives
    INVOICE ||--|{ INVOICE_LINE : contains
    INVOICE ||--o{ PAYMENT : "is paid by"
    INVOICE }o--o{ EXCHANGE_RATE : "converted with"
```

The billing rules are listed at the top of [billing.py](../backend/app/services/billing.py). Database constraints also reject wrong totals, unknown statuses and payments that are not positive.

## Decisions and trade-offs

| Decision | Reason | Trade-off |
|---|---|---|
| Derive `paid`, `partially_paid` and `overdue`; store only `draft`, `issued` and `void` | A stored "overdue" flag becomes wrong as time passes | Queries do more work |
| EUR base currency with fixed, synthetic, dated rates | Rankings need one currency, and tests must be reproducible | Rates are not real |
| Payment status and days overdue are separate values | An invoice can be partly paid and overdue at once | Two fields to show instead of one |
| Convert and round each invoice, then add up | Every report gives the same total | Can differ by cents from converting one large sum |
| A missing exchange rate is an error | Better than a total that is silently wrong | The whole report fails until the rate is added |
| One PostgreSQL database with pgvector | No second data store to run or keep in sync | Fewer features than a dedicated vector database |
| Exact vector search | An approximate index gains nothing with about 10 policies | Would need revisiting at large scale |
| Local LLM through Ollama | No cost, and data stays on the machine | Slower and less accurate than large hosted models |
| Synchronous SQLAlchemy | Simple and reliable on Windows; FastAPI uses worker threads | Lower ceiling for concurrent requests |
| Approvals in our own table, not a paused LangGraph run | One source of truth that is easy to audit | The agent does not resume automatically after approval |

## Safety boundaries

- The agent can only create a *pending* action. A separate endpoint checks the role and the exact approved content before writing to a simulated outbox. No real email is sent.
- Policy text is treated as untrusted. The main protection against prompt injection is that no tool can perform an external action.
- Demo users are for demonstration only. This application is not production-secure.
