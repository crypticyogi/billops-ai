# BillOps AI

An AI agent for billing and invoice operations, built in phases as a portfolio project. It runs entirely on your own computer, with synthetic data and no paid services.

**Status: Phase 2 (billing backend).** Read-only APIs calculate balances, overdue invoices and reports from synthetic data. The frontend only has a System Status page so far, and there are no AI features yet. See the [roadmap](docs/roadmap.md) for what comes next and the [architecture](docs/architecture.md) for the target design.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy, Alembic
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

3. Create the tables, load the demo data and start the backend:

   ```powershell
   cd backend
   uv sync
   uv run alembic upgrade head
   uv run python -m app.seed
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

## Billing API

Every request needs an `as_of` date, because balances and overdue days depend on it. The demo data ends on 2026-12-15, so use that date.

| Endpoint | Returns |
|---|---|
| `GET /api/invoices` | Invoices, filtered by customer, payment status or days overdue |
| `GET /api/invoices/{invoice_number}` | One invoice with its lines and payments |
| `GET /api/customers` | Customers with open and overdue balances |
| `GET /api/customers/{customer_number}` | One customer with balances by currency |
| `GET /api/reports/summary` | Totals, balances by currency and an aging report |
| `GET /api/reports/top-customers` | Customers ranked by outstanding balance |

Example: <http://localhost:8000/api/reports/top-customers?as_of=2026-12-15&min_days_overdue=31>

All customers, invoices, payments and exchange rates are invented. To reload them, run `uv run python -m app.seed --reset` in `backend/`. This deletes the existing billing data.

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
