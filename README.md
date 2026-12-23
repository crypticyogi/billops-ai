# BillOps AI

An AI agent for billing and invoice operations, built in phases as a portfolio project. It runs entirely on your own computer, with synthetic data and no paid services.

**Status: Phase 5 (frontend).** The web app shows totals, invoices, customers and reports. An assistant answers questions about billing data and company policies, using small models that run on your own computer. The backend calculates all figures from synthetic data. See the [roadmap](docs/roadmap.md) for what comes next and the [architecture](docs/architecture.md) for the target design.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy, Alembic
- **AI:** LangGraph, and a local model through Ollama
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, TanStack Query
- **Database:** PostgreSQL 17 with pgvector, in Docker

## Run it locally

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), [uv](https://docs.astral.sh/uv/) and Node.js 24. The commands are for PowerShell.

1. Create your settings file, then open `.env` and change the password:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Start the database from the repository root:

   ```powershell
   docker compose up -d --wait
   ```

3. Create the tables, load the demo data and policies, and start the backend. The first `app.ingest` downloads a 67 MB search model:

   ```powershell
   cd backend
   uv sync
   uv run alembic upgrade head
   uv run python -m app.seed
   uv run python -m app.ingest
   uv run uvicorn app.main:create_app --factory --reload
   ```

4. Start the frontend in a second terminal:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

Open <http://localhost:5173> for the app or <http://localhost:8000/docs> for the API documentation.

To stop the database, run `docker compose stop`. Its data is kept in a Docker volume.

## Pages

| Page | Shows |
|---|---|
| Overview | Outstanding and overdue totals, and how long invoices are overdue |
| Invoices, Customers | Lists with filters and paging, and a detail page for each record |
| Assistant | The data behind an answer first, then the answer with its sources |
| Reports | Top customers and balances by currency |
| System status | Whether the backend and the database are reachable |

The date in the header applies to every page. It starts at 2026-12-15, where the demo data ends.

## Billing API

Every request needs an `as_of` date, because balances and overdue days depend on it. The demo data ends on 2026-12-15, so use that date.

| Endpoint | Returns |
|---|---|
| `GET /api/invoices` | Invoices, filtered by customer number, customer name, payment status or days overdue |
| `GET /api/invoices/{invoice_number}` | One invoice with its lines and payments |
| `GET /api/customers` | Customers with open and overdue balances, with a search by name or number |
| `GET /api/customers/{customer_number}` | One customer with balances by currency |
| `GET /api/reports/summary` | Totals, balances by currency and an aging report |
| `GET /api/reports/top-customers` | Customers ranked by outstanding balance |

Example: <http://localhost:8000/api/reports/top-customers?as_of=2026-12-15&min_days_overdue=31>

All customers, invoices, payments and exchange rates are invented. To reload them, run `uv run python -m app.seed --reset` in `backend/`. This deletes the existing billing data.

## AI assistant

The assistant needs [Ollama](https://ollama.com/download) and one model (1.6 GB). Everything else works without it.

```powershell
ollama pull bonsai-2:4b
```

Then open the Assistant page, or ask through the API while the backend is running:

```powershell
$body = @{ question = "Which customer owes us the most?"; as_of = "2026-12-15" } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/api/agent/runs -Method Post -ContentType "application/json" -Body $body
```

| Endpoint | Returns |
|---|---|
| `POST /api/agent/runs` | The answer and the data behind it |
| `POST /api/agent/runs/stream` | The same as server-sent events, with the data first |
| `GET /api/agent/runs/{id}` | The trace: every model call and tool call |
| `GET /api/policies/search?q=...` | Matching policy sections, without the language model |

The model only chooses a tool and explains the result. It never calculates totals or writes SQL. On a laptop without a graphics card, an answer takes about a minute. See the [evaluation](backend/evals/README.md) for accuracy, speed and known mistakes.

For questions about company rules, the assistant searches the invented policies in `backend/policies/` and names its sources. After changing a policy, run `uv run python -m app.ingest` again.

**Optional:** the assistant can use Google Gemini's free tier instead. This is off by default. Read the [conditions](docs/costs.md#optional-gemini-free-tier) first, then follow the notes in `.env.example`.

## Health checks

| Endpoint | Question | If the database is down |
|---|---|---|
| `GET /api/health/live` | Is the process running? | 200 |
| `GET /api/health/ready` | Is the database reachable? | 503 |

## Checks

In `backend/`, with the database running. The tests create their own database and do not touch the demo data:

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy app
```

In `frontend/`:

```powershell
npm run test
npm run lint
npm run build
```

GitHub Actions is configured to run the same checks on pull requests and on pushes to `main`.
