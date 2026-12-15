# DZ-Investigate AI

DZ-Investigate AI is an investigation copilot for banking analysts reviewing fraud and anti-money laundering and counter-financing of terrorism (AML/CFT) alerts. The project aims to help analysts assemble evidence, consult regulations, and draft investigation reports for mandatory human validation. Final banking decisions remain with authorized humans. All future banking data will be synthetic.

## Development phase

**Final application — Phases 10–15.** See [startup and the demo walkthrough](#final-application), or [Phases 7–9 workflow validation](docs/phases-7-9-validation.md). The status page checks FastAPI and PostgreSQL and lets a developer explicitly test a configured Groq model. The CPU-only dataset pipeline creates a fictional Algerian banking ledger for future investigation workflows. See the [dataset guide](docs/dataset-description.md) for generation, validation, and analysis. Phase 2 adds synthetic KYC, calculated financial profiles, supporting documents, and complaints in separate exports. The [enrichment methodology](docs/enrichment-methodology.md) documents reproduction, historical availability, and evidence provenance. Phase 3 imports the operational releases into PostgreSQL and exposes internal historical retrieval. See the [database import guide](docs/database-import-guide.md) and [schema architecture](docs/database-architecture.md). Phase 4 adds explainable synthetic monitoring alerts. See the [monitoring architecture and commands](docs/alert-engine-architecture.md). Phase 5 adds scoped historical tools, exact calculations, evidence verification, and controlled draft persistence. See the [toolkit architecture and reproduction commands](docs/investigation-toolkit-architecture.md). Phase 6 adds historical Algerian regulatory retrieval. See the [regulatory validation](docs/phase-6-validation.md).

## Stack and architecture

React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Lucide React, and React Router provide the interface. Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, and PostgreSQL 16 with pgvector provide the service and storage layers. Groq supplies GPT-OSS completions. Pytest, Docker Compose, Git, and GitHub support development. NetworkX analyzes transaction relationships. LangGraph runs the investigation workflow and pauses drafts for human review.

```mermaid
flowchart LR
    Browser["React system status"] -->|"GET health and metadata"| API["FastAPI"]
    Browser -->|"Explicit POST connectivity test"| API
    API -->|"SQLAlchemy SELECT 1"| DB[("PostgreSQL 16 / pgvector")]
    Migration["Alembic"] -->|"Enable vector extension"| DB
    API --> Provider["LLM service interface"]
    Provider -->|"Groq HTTPS completion"| Groq["GPT-OSS"]
```

| Path | Purpose |
| --- | --- |
| `backend/app/` | API, settings, database lifecycle, schemas, LLM adapter, and reserved Python packages |
| `backend/migrations/`, `backend/tests/` | Versioned database setup and automated tests |
| `frontend/src/` | Status page, shared layout and components, API client, hooks, and types |
| `data/{raw,processed,synthetic,regulatory}/` | Reserved local data directories |
| `docs/`, `notebooks/`, `evaluation/`, `scripts/` | Project documentation and reserved team workspaces |

## Docker development

For separate Vercel frontend/backend projects, external PostgreSQL and checkpoint setup, persistent source-document storage, and production environment variables, see [DEPLOYMENT.md](DEPLOYMENT.md). Vercel uses the lean backend runtime requirements and defaults to lexical regulatory retrieval so it does not download the local BGE-M3 model during cold start.

For a temporary WSL hackathon demo using local PostgreSQL, Caddy and a Cloudflare Quick Tunnel, see [DEMO.md](DEMO.md) and run `bash start_demo.sh` from the repository root.

Install Git and Docker Engine with the Compose plugin on Linux, or Docker Desktop with Linux containers on Windows. Run from the repository root.

```bash
cp .env.example .env                  # Linux
```

```powershell
Copy-Item .env.example .env           # Windows PowerShell
```

Choose a local `POSTGRES_PASSWORD` in `.env`. If you set `DATABASE_URL`, keep its credentials and database name consistent with the PostgreSQL settings and URL-encode reserved characters. Compose sets the backend database address to `database:5432`.

```bash
docker compose up --build
```

Open the [status page](http://localhost:5173) and [Swagger UI](http://localhost:8000/docs). PostgreSQL stays on the Compose network. Alembic runs when the backend container starts. Backend Python modules and frontend source reload on edits. Rebuild after changing dependencies or other image inputs. Run `docker compose down` to stop the stack and retain the database volume. If a host port is occupied, set `BACKEND_PORT` or `FRONTEND_PORT` in `.env` and update `VITE_API_BASE_URL` or `CORS_ORIGINS` respectively.

## Local development

Install Python 3.12 and Node.js 22.13+ with npm. Run PostgreSQL with pgvector locally or use the database-only Compose instructions in the [development guide](docs/development-guide.md). A native backend defaults to `localhost:5432`. Set `POSTGRES_PORT` for a custom loopback port or provide a `DATABASE_URL` for a different server. Create the configured database and role before running Alembic. Start each command block from the repository root.

### Linux

```bash
python3.12 -m venv backend/.venv
source backend/.venv/bin/activate
cd backend
python -m pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Windows PowerShell

```powershell
py -3.12 -m venv backend/.venv
Set-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend in a second terminal

```bash
cd frontend
npm ci
npm run dev
```

For a custom API address, set `VITE_API_BASE_URL` in `frontend/.env.local` and restart Vite. The browser defaults to `http://localhost:8000`. Set backend `CORS_ORIGINS` to a JSON array of permitted frontend origins. Compose reads the public API URL from the root `.env`. For a custom local backend listener, pass the corresponding Uvicorn host and port flags. Compose uses `BACKEND_PORT` for the host mapping.

### Groq configuration

Set `GROQ_API_KEY` in the private root `.env` and restart the backend. Recreate the backend container in Compose to reload its environment. The default model is `openai/gpt-oss-20b`. Set `LLM_MODEL=openai/gpt-oss-120b` to switch models. `LLM_TEMPERATURE`, `LLM_MAX_COMPLETION_TOKENS`, and `LLM_TIMEOUT` control completion requests. Only the explicit test button or a POST to the LLM health endpoint triggers a provider request.

| Method and path | Expected behavior |
| --- | --- |
| `GET /api/health` | Backend liveness |
| `GET /api/health/database` | Executes `SELECT 1`, returns 503 if unavailable |
| `POST /api/health/llm` | Explicit, small Groq completion. Missing credentials or upstream errors return a safe error code |
| `GET /api/info` | Project metadata and provider configuration state |
| `GET /docs`, `GET /openapi.json` | Swagger UI and OpenAPI schema |

## Testing

```bash
# From backend, with the Python environment active
pytest

# From frontend
npm run lint
npm run build

# From the repository root, after creating .env
docker compose config --quiet
docker compose ps
```

[Phase 0 validation](docs/phase-0-validation.md) covers live database checks, optional integration tests, and manual provider testing.

## Troubleshooting

- If backend startup stalls in Compose, check `docker compose ps` and `docker compose logs database backend`. Match the role, password, and database in `DATABASE_URL` to the initialized volume. Editing `POSTGRES_PASSWORD` leaves an existing database role's password unchanged.
- If Alembic reports a missing extension, use a PostgreSQL installation with pgvector installed and a migration user allowed to create the extension.
- If the page cannot reach the API, check the browser API URL, host port mapping, and exact frontend origin in `CORS_ORIGINS`.
- If Groq reports an authentication or model error, check the API key and model in the Groq console. After a rate limit, wait before testing again.

## Collaboration

Use `main` for validated milestones and `develop` for integration. Open pull requests targeting `develop` from `feature/backend`, `feature/frontend`, `feature/data`, or `feature/ai`. See the [development guide](docs/development-guide.md), [architecture](docs/architecture.md), and [team responsibilities](docs/team-responsibilities.md).

Phase 6 adds official PDF acquisition, article-aware Arabic and French extraction, pgvector and lexical ranking, and point-in-time citation checks. See the [regulatory architecture and reproduction commands](docs/regulatory-rag-architecture.md). The corpus and applicability mappings require qualified legal or compliance review before real banking use.

## Final application

Set `POSTGRES_PASSWORD`, `DZ_DEMO_ANALYST_PASSWORD` and `DZ_DEMO_ADMIN_PASSWORD` in the root `.env`. Choose separate demo passwords of at least 12 characters. Optionally set `GROQ_API_KEY` and keep it on the backend.

```bash
docker compose up --build
```

Open [the portal](http://localhost:5173) and sign in as `analyst` or `admin`. Compose applies the portal migration, imports the existing synthetic release into an empty database, recreates monitoring alerts if that table is empty, and ingests the local regulatory PDFs if needed. It uses the repository's existing datasets. The Dashboard links to the existing R01, R09 and R10 alerts. Open an alert, select **Start investigation**, and follow the persisted agent and tool activity. Open **Fraud Investigation** for live per-agent traces, a checkpoint-safe pause and resume, the scoped graph, and the final report. Report revisions keep the original AI findings separate from analyst section amendments. Open **Regulatory Intelligence** for saved chat history and streamed, citation-checked answers. Historical chats keep their selected cutoff, and contemporary chats retain a dated research snapshot.

Use `DZ_COOKIE_SECURE=1` with HTTPS. The local demo defaults to same-site HTTP. For a separate checkpoint database, set `INVESTIGATION_CHECKPOINT_DSN` to an accessible PostgreSQL DSN. Regulatory search defaults to lexical retrieval. On a backend with the Phase 6 regulatory dependencies and the pinned model already cached, set `DZ_REGULATORY_DENSE=1` to enable hybrid retrieval. Settings displays the active retrieval mode. `DZ_PUBLIC_TEAM` accepts a JSON array of public objects with `name` and `role` fields.

For native development, install `backend/requirements-portal.txt`, run `alembic -c backend/alembic.ini upgrade head` and `PYTHONPATH=backend python scripts/bootstrap_portal.py`. Export the demo password variables in the backend process environment, start `PYTHONPATH=backend python -m uvicorn app.main:app --port 8000`, and run `npm ci && npm run dev` in `frontend`. Point `VITE_API_BASE_URL` at the backend when using separate development origins.

```bash
PYTHONPATH=backend DZ_RUN_PORTAL_TESTS=1 python -m pytest -q backend/tests/portal
npm --prefix frontend run test
npm --prefix frontend run lint
npm --prefix frontend run build
```

The portal test copies the migrated synthetic database to a disposable PostgreSQL database and uses a mocked Groq provider. Run it using a database administrator on an isolated development cluster. See [implementation progress](PROGRESS.md) for the final validation results.

### Investigation Copilot V2 workspace

Apply the latest migration before starting the portal.

```bash
.venv/bin/alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:app --port 8000
```

In a second terminal, start the frontend for the same synthetic database environment.

```bash
VITE_API_BASE_URL=http://localhost:8000 npm --prefix frontend run dev
```

Use the **Investigation Plan** tab for rule-specific checks, progress, and stored plan updates. **Hypotheses** lists recorded assessments. **Evidence** includes verification history, and **Timeline** provides recorded snapshots and independently tracked replay. **Related Cases** shows accessible investigations with exact shared alert entities.

The [implementation status](IMPLEMENTATION_STATUS.md) documents the migration, API, demonstration steps, test results, and remaining V2 scope.
