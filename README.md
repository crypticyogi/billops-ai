# BillOps AI

An AI agent for billing and invoice operations, built in phases as a portfolio project. It runs entirely on your own computer, with synthetic data and no paid services.

**Status: Phase 1 (foundation).** The frontend, backend and database are connected, and a System Status page shows their health. There are no billing or AI features yet. See the [roadmap](docs/roadmap.md) for what comes next and the [architecture](docs/architecture.md) for the target design.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy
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

3. Start the backend:

   ```powershell
   cd backend
   uv sync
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

## Health checks

| Endpoint | Question | If the database is down |
|---|---|---|
| `GET /api/health/live` | Is the process running? | 200 |
| `GET /api/health/ready` | Is the database reachable? | 503 |

## Checks

In `backend/`, with the database running:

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
