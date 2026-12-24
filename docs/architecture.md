# Architecture

This describes the target design. See [roadmap.md](roadmap.md) for what is built so far.

```mermaid
flowchart TD
    UI[React frontend] -->|HTTP and server-sent events| API[FastAPI routes]
    API --> SVC[Services: business rules and calculations]
    API --> AGENT[LangGraph agent]
    AGENT <--> LLM[Local LLM via Ollama, or optionally Gemini]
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
2. The LLM requests a tool, such as `get_top_customers_by_outstanding_balance(min_days_overdue=31, limit=5)`.
3. Pydantic validates the arguments, the service runs a parameterised query, and the call is logged.
4. The LLM receives the result and writes an explanation.
5. The UI shows that text beside a table built directly from the tool result.

## Agent

The code is in [backend/app/agent/](../backend/app/agent/).

```mermaid
flowchart LR
    Q[Question] --> M[call_model]
    M -->|tool requested| T[run_tools]
    T --> M
    M -->|no tool requested| A[Answer]
```

- **Tools:** six read-only wrappers around the billing and policy services, and one that creates a reminder draft. Pydantic validates the arguments. Errors go back to the model, so it can correct itself.
- **Limits:** at most four model calls per question, three tool calls per turn, and one time limit for the whole run.
- **Date:** the backend sets `as_of`. The model has no way to choose it, or the user's role.
- **Amount check:** amounts in the answer that no tool returned are listed as `unverified_amounts`. This catches invented or miscalculated amounts, but not a correct amount attached to the wrong customer.
- **Traces:** every model call and tool call is saved in `agent_runs` and `agent_steps`. No cloud tracing service is used.
- **Long lists:** the model sees the first five rows and the total number. The user gets all requested rows.
- **Data before text:** `POST /api/agent/runs/stream` sends each tool result as soon as it exists. The written answer follows, because the local model needs much longer for it.
- **Model choice:** the local model is the default. Gemini is an optional setting behind the same small interface.

## Policy search (RAG)

```mermaid
flowchart LR
    F[Policy files] -->|app.ingest| E[Vectors] --> DB[(pgvector)]
    Q[Question] --> V[Vector] --> DB
    DB --> S[Best three sections] --> M[Model] --> A[Answer with sources]
```

- **Documents:** ten invented policies in [backend/policies/](../backend/policies/), stored as one row per section.
- **Search:** a small model on this computer turns text into vectors. PostgreSQL compares the question with every section.
- **Sources:** they come from the search results, not from the model. Sources in the answer that the search did not return are listed as `unverified_sources`. If the model names a policy without searching at all, the backend sends it back once to search first.
- **Hidden instructions:** the prompt tells the model to ignore instructions inside policy text. That alone is not reliable. The real protection is that no tool can approve, send or change anything. The worst result is an unwanted draft, which a person can reject.
- **Known gap:** plain numbers in answers, such as a number of days, are not checked against the policy text.

## Frontend

The code is in [frontend/src/](../frontend/src/).

- **Money stays text:** amounts arrive as text, and the frontend only adds separators. Totals always come from the backend. Numbers are used only for the length of chart bars.
- **One date:** the `as_of` date in the header applies to every page. It returns to 2026-12-15 after a reload.
- **Filters in the URL:** the back button and bookmarks work. Filtering and paging happen in the database.
- **Shared tables:** the pages and the assistant show billing data with the same components.
- **Assistant stream:** the page reads `POST /api/agent/runs/stream` with `fetch`, because the browser's `EventSource` only supports GET. If the connection breaks, the data that already arrived stays visible.
- **Switching pages:** the current question is held above the pages, so it continues in the background. A reload loses it.

## Human approval

The rules are in [reminders.py](../backend/app/services/reminders.py).

```mermaid
stateDiagram-v2
    [*] --> pending: draft by a user or the assistant
    pending --> approved: person approves, copy goes to the outbox
    pending --> rejected: person gives a reason
    pending --> outdated: the invoice has changed
```

- **Draft:** the backend chooses the level from the days overdue (POL-02) and fills a template. The model only supplies the invoice number.
- **Permissions:** clerk and team lead decide on first and second reminders, only the team lead on final notices.
- **Checks before approval:** invoice status, outstanding balance, POL-02 rules, reminders approved earlier, and the exact text. The text is compared through a hash, a fingerprint that changes with every character.
- **Date:** the checks use the reviewer's `as_of` date, which cannot be before the date of the draft. The audit log also stores the real time.
- **Manual check:** disputes and payment plans are not in the database. The reviewer must confirm that there are none, and the audit log records this as a check by hand.
- **One transaction:** the decision, the outbox entry and the audit entry are saved together or not at all. The invoice row is locked meanwhile, so a second request or a new payment has to wait.
- **No duplicates:** repeating an approval returns the same result. A unique constraint also allows only one outbox entry per reminder.
- **Audit log:** a database trigger refuses updates and deletions. A database administrator could still remove the trigger.

## Data model

```mermaid
erDiagram
    CUSTOMER ||--o{ INVOICE : receives
    INVOICE ||--|{ INVOICE_LINE : contains
    INVOICE ||--o{ PAYMENT : "is paid by"
    INVOICE }o--o{ EXCHANGE_RATE : "converted with"
    INVOICE ||--o{ REMINDER : "is reminded by"
    REMINDER ||--o| OUTBOX : "is copied to"
    REMINDER ||--|{ AUDIT_EVENT : "is recorded in"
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
| Search by meaning only, no keyword search | Measured: adding keywords made the results [worse](../backend/evals/README.md) | Rare exact terms could be missed in a larger collection |
| Exact vector search | An approximate index gains nothing with about 10 policies | Would need revisiting at large scale |
| Ollama's own client, without the LangChain wrapper | One time limit covers the whole reply, and there is less code to explain | Switching model providers means writing a small class |
| Small local model (4B, heavily compressed) | Fits in the memory of a normal laptop | Answers take about a minute without a graphics card |
| Local LLM through Ollama | No cost, and data stays on the machine | Slower and less accurate than large hosted models |
| Aging chart without a chart library | Five bars need only HTML and CSS, and the chart is also a readable table | A more complex chart would need a library |
| Reminder text from a template, not from the model | Every amount and rule in it is correct, and the same draft always gives the same text | Less personal wording |
| A second reminder does not require a first one | The demo data has no reminder history, so most invoices would be blocked | A customer can receive a final notice first |
| Reminders store the invoice number, not a database link | The history survives when the demo data is loaded again | The database does not check that the invoice exists |
| Synchronous SQLAlchemy | Simple and reliable on Windows; FastAPI uses worker threads | Lower ceiling for concurrent requests |
| Approvals in our own table, not a paused LangGraph run | One source of truth that is easy to audit | The agent does not resume automatically after approval |

## Safety boundaries

- The agent can only create a *pending* draft. A separate endpoint checks the role and the exact approved text before writing to a simulated outbox. No real email is sent.
- Policy text is treated as untrusted. The main protection against prompt injection is that no tool can perform an external action.
- **Demo roles are not authentication.** The browser sends the chosen role without a password, so anyone can claim to be the team lead. The permission checks are real, but the login is simulated. This application is not production-secure.
