# Roadmap

Each phase needs the owner's approval before it starts.

| Phase | Scope | Status |
|---|---|---|
| 1. Foundation | Repo, database, backend and frontend skeletons, health checks, basic CI | Done |
| 2. Billing backend | Schema, migrations, synthetic data, billing APIs, database tests | Done |
| 3. AI agent | Local model evaluation, LangGraph workflow, tools, tracing | Done |
| 4. RAG | Policy ingestion, embeddings, retrieval, citations | Done |
| 5. Frontend | Overview, invoices, customers, AI assistant, reports | Done |
| 6. Human approval | Reminder drafts, approvals, audit log, simulated outbox | **In progress** |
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
- [x] **Step 5: CI and README**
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

## Phase 2

Goal: correct billing figures from synthetic data, through read-only APIs. The agent and the dashboard will use the same services later.

- [x] **Schema and migration:** customers, invoices, invoice lines, payments and exchange rates.
- [x] **Synthetic data:** a repeatable seed script with 40 customers and 400 invoices.
- [x] **Services:** balances, payment status, days overdue, EUR conversion, aging and top customers.
- [x] **APIs:** invoices, customers, summary and top customers.
- [x] **Tests:** run against a separate PostgreSQL test database that is built with the migrations.
- [x] **CI passes on GitHub.**

Not included in this phase: user roles and any endpoint that changes data.

## Phase 3

Goal: answer billing questions in plain language, with every figure taken from the billing service.

- [x] **Tools:** five read-only wrappers around the billing service.
- [x] **Agent:** LangGraph loop with step and time limits, and a check for invented amounts.
- [x] **Tracing:** every model and tool call is stored in PostgreSQL.
- [x] **APIs:** ask a question, ask with streamed progress, and read a trace.
- [x] **Evaluation:** `bonsai-2:4b` on 20 questions. A second model was planned but not measured.
- [x] **Optional Gemini mode:** off by default. Checked with a real key on 7 of the 20 questions, then the free limit was reached.
- [x] **CI passes on GitHub.**

## Phase 4

Goal: answer questions about company rules from policy documents, and name the source.

- [x] **Documents:** ten invented policies with 31 sections.
- [x] **Search:** local vectors in PostgreSQL, measured separately from the language model.
- [x] **Assistant:** a sixth tool, with sources taken from the search results.
- [x] **Safety:** a test with hidden instructions inside a policy.
- [x] **CI passes on GitHub.**

## Phase 5

Goal: use everything built so far in the browser, without any calculation in the frontend.

- [x] **Overview:** outstanding and overdue totals, and an aging chart.
- [x] **Invoices and customers:** lists with filters and paging, and detail pages.
- [x] **AI assistant:** the data first, then the answer with its sources. Waiting state, errors and warnings.
- [x] **Reports:** top customers and balances by currency.
- [x] **API:** customer search by name for the invoice and customer lists.
- [x] **Tests:** simulated replies, so no language model is needed.
- [x] **CI passes on GitHub.**

## Phase 6

Goal: the assistant or a user can draft a payment reminder, but only a person can approve it.

- [x] **Drafts:** the backend chooses the level from POL-02 and writes the text from a template.
- [x] **Approval:** permissions by role, a manual check for disputes and payment plans, and a full check of the invoice before every approval.
- [x] **Outbox:** simulated. No email is sent.
- [x] **Audit log:** the database refuses to change or delete entries.
- [x] **Assistant:** a seventh tool that can only create drafts.
- [x] **Pages:** approvals, outbox and a draft button on the invoice page.
- [x] **Fix:** assistant runs no longer stay on "running" when the browser disconnects or the backend stops.
- [ ] **CI passes on GitHub** after an approved push.
