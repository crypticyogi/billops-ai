# Roadmap

Each phase needs the owner's approval before it starts.

| Phase | Scope | Status |
|---|---|---|
| 1. Foundation | Repo, database, backend and frontend skeletons, health checks, basic CI | **In progress** |
| 2. Billing backend | Schema, migrations, synthetic data, billing APIs, database tests | Not started |
| 3. AI agent | Local model comparison, LangGraph workflow, tools, tracing | Not started |
| 4. RAG | Policy ingestion, embeddings, retrieval, citations | Not started |
| 5. Frontend | Overview, invoices, customers, AI assistant, reports | Not started |
| 6. Human approval | Reminder drafts, approvals, audit log, simulated outbox | Not started |
| 7. Production engineering | Evaluation, app Dockerfiles, full documentation, demo video | Not started |

**Deferred:** PDF reports, real login, real email, live exchange rates, multiple agents, cloud hosting.

## Phase 1

Goal: one page in the browser showing that the frontend, backend and database are connected. No billing features.

- [x] **Step 0: Prepare.** Clone outside OneDrive, create branch `phase-1-foundation`, add project documents.
- [x] **Step 1: Repository hygiene**
  - Remove the `lib/` and `lib64/` rules from `.gitignore` (they would hide a frontend `src/lib` folder). Add `node_modules/`.
  - Add `.gitattributes` for consistent line endings, and `.env.example`.
- [x] **Step 2: Database**
  - `docker-compose.yml`: PostgreSQL 17 with pgvector, named volume, health check, port bound to localhost only.
  - Only the database runs in Docker for now. App Dockerfiles come in Phase 7.
- [x] **Step 3: Backend**
  - FastAPI managed by `uv`: typed settings, structured logs with request IDs, SQLAlchemy engine with short connection timeouts.
  - `GET /api/health/live`: is the process running?
  - `GET /api/health/ready`: is the database reachable? Returns 503 with a safe message if not.
  - Tests: live; ready with and without the database; errors do not leak credentials.
- [x] **Step 4: Frontend**
  - Vite, React, TypeScript, Tailwind, TanStack Query, React Router.
  - App shell and a System Status page with loading, healthy and error states.
  - Vite proxies `/api` to the backend. Vitest covers the healthy and error states.
- [ ] **Step 5: CI and README** (written; CI has not run on GitHub yet)
  - GitHub Actions on standard runners. Backend: Ruff, mypy, Pytest with Postgres. Frontend: ESLint, type check, Vitest, build.
  - README with setup steps that have actually been run and an honest status.

### Phase 1 is done when

1. `docker compose ps` shows the database as healthy.
2. In `backend/`: `uv run pytest`, `uv run ruff check .` and `uv run mypy app` pass.
3. Both health endpoints return 200, and `http://localhost:8000/docs` loads.
4. In `frontend/`: `npm run test`, `npm run lint` and `npm run build` pass, and `http://localhost:5173` shows a healthy status.
5. With the database stopped, ready returns 503, live returns 200, and the page shows a clear error. It recovers when the database restarts.
6. `git status` shows no `.env`, `node_modules` or `.venv`.
7. CI passes on GitHub after an approved push.
8. No API key, new account or payment details were needed.
