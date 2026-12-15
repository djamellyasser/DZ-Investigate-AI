# Deployment

This guide keeps the existing Docker/local workflow and adds two Vercel projects. The backend remains FastAPI; Vercel’s Python runtime imports `backend/index.py`. The frontend is a static Vite build. The frontend’s `/api/*` rewrite proxies to the backend domain so browser cookies remain same-origin.

## Vercel project configuration

Create two projects from the same Git repository.

### Backend project

| Setting | Value |
| --- | --- |
| Root Directory | `backend` |
| Framework Preset | Other / Python (FastAPI) |
| Python | `3.12` (`backend/.python-version`) |
| Install Command | Default Python install from `requirements.txt` |
| Build Command | None required |
| Output Directory | None |
| Function entry | `index.py` |
| Maximum function duration | 60 seconds in `backend/vercel.json` |

Required server-side Environment Variables:

| Name | Value / use |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | External PostgreSQL URL using `postgresql+psycopg://…?sslmode=require`; use the application role |
| `GROQ_API_KEY` | Backend-only Groq key |
| `LLM_PROVIDER` | `groq` |
| `LLM_MODEL` | `openai/gpt-oss-20b` or another model supported by the configured account |
| `LLM_TEMPERATURE` | `0.2` |
| `LLM_MAX_COMPLETION_TOKENS` | `1024` |
| `LLM_TIMEOUT` | `30` seconds |
| `CORS_ORIGINS` | JSON list of exact HTTPS frontend origins, for example `["https://your-frontend.vercel.app"]` |
| `DZ_DEMO_ANALYST_PASSWORD` | Unique secret, at least 12 characters |
| `DZ_DEMO_ADMIN_PASSWORD` | Optional separate admin secret, at least 12 characters when enabled |
| `DZ_COOKIE_SECURE` | `1` |
| `INVESTIGATION_CHECKPOINT_DSN` | Persistent PostgreSQL session-pooler DSN, with TLS; provision tables once as below |
| `DZ_OBJECT_BUCKET` | Private S3-compatible bucket containing the PDFs |
| `DZ_OBJECT_ENDPOINT_URL` | S3 endpoint URL (set for R2 or another compatible provider) |
| `AWS_REGION` | Provider region; R2 commonly uses `auto` |
| `AWS_ACCESS_KEY_ID` | Server-side object-storage credential |
| `AWS_SECRET_ACCESS_KEY` | Server-side object-storage credential |
| `DZ_REGULATORY_DENSE` | `0` for lexical RAG, the Vercel-safe default |

Optional remote dense retrieval requires `DZ_EMBEDDING_API_URL`, `DZ_EMBEDDING_API_KEY`, `DZ_EMBEDDING_MODEL_ID=BAAI/bge-m3`, and `DZ_EMBEDDING_REVISION` equal to `revision` in `configs/regulatory_rag.yaml`. The endpoint must implement the OpenAI-compatible `/v1/embeddings` response shape and reproduce the indexed BGE-M3 model, revision, pooling, and 1024-dimensional vectors. The application normalizes returned vectors and rejects dimension or model-revision mismatches. Do not point it at a different embedding model without reindexing the corpus.

The app fails clearly at startup when the database, Groq key, analyst password, or HTTPS CORS origin is missing. On Vercel, `/ready` also requires the object bucket. No `SESSION_SECRET` is used: sessions are cryptographically random opaque cookies whose digests are stored in PostgreSQL. Do not replace them with browser storage.

### Frontend project

| Setting | Value |
| --- | --- |
| Root Directory | `frontend` |
| Framework Preset | Vite |
| Node.js | `22.x` or newer (package requires `>=22.13`) |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| `VITE_API_BASE_URL` | Leave unset in production so the same-origin `/api` proxy is used |
| `VITE_DZ_TEAM` | Optional public JSON only; never put secrets here |

`frontend/vercel.json` forwards `/api/:path*` to `https://backend-nuod.vercel.app/api/:path*` before its SPA fallback to `/index.html`. This preserves `/api/portal/...` paths. Do not add `/api` twice to `VITE_API_BASE_URL`. If the backend domain changes, update the single rewrite destination and deploy the frontend again.

## Database, checkpoints, and source documents

Use a remote PostgreSQL service with the `vector` extension enabled. Configure its TLS URL for the backend and a migration-capable URL for one-time administration. Never use a local Docker hostname from Vercel. The SQLAlchemy pool is constrained to one connection per serverless instance and disables prepared statements for pooler compatibility.

Run migrations as a separate deployment step, not at function startup:

```bash
DATABASE_URL="$MIGRATION_DATABASE_URL" .venv/bin/alembic -c backend/alembic.ini upgrade head
```

Set `DATABASE_URL` in the backend runtime to the restricted application role after migrations and grants are in place. The function never imports or seeds a dataset on startup.

LangGraph state and idempotent tool results are stored in PostgreSQL. Use a session-mode pooler for `INVESTIGATION_CHECKPOINT_DSN` (not transaction pooling because per-investigation advisory locks require a stable session). Provision the checkpoint schema once:

```bash
INVESTIGATION_CHECKPOINT_DSN="$CHECKPOINT_DSN" PYTHONPATH=backend .venv/bin/python scripts/setup_checkpoints.py
```

The serverless investigation budget is capped at 45 seconds against a 60-second function maximum. Checkpoints and the existing recover/resume endpoint preserve interrupted work. For sustained high-volume or investigations requiring longer execution, run the same backend in a durable worker service rather than increasing a Hobby function beyond its plan limit.

Regulatory source PDFs and synthetic customer-document PDFs are not packaged in the function and are not written to ephemeral disk. Upload the existing files to the private object bucket before enabling production readiness:

```bash
DZ_OBJECT_BUCKET="$DZ_OBJECT_BUCKET" \
AWS_ACCESS_KEY_ID="$AWS_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$AWS_SECRET_ACCESS_KEY" \
AWS_REGION="$AWS_REGION" DZ_OBJECT_ENDPOINT_URL="$DZ_OBJECT_ENDPOINT_URL" \
PYTHONPATH=backend .venv/bin/python scripts/upload_assets_s3.py
```

Objects are stored under `regulatory/raw/` and `enriched/documents/`. The uploader refuses to overwrite an existing object whose SHA-256 differs. API retrieval verifies bytes against the existing database hash. Regulatory chunks, citations, and vectors stay in PostgreSQL; remote PDFs provide source verification and viewing. Report PDFs are rendered from a selected immutable report revision and returned directly, not saved to local disk.

Import the existing synthetic banking release only as an explicit operation on a new/empty database. First verify database identity and table counts. The bootstrap only imports the release when its transaction table is empty, and it is not part of an invocation or deployment hook:

```bash
PYTHONPATH=backend .venv/bin/python scripts/bootstrap_portal.py
```

This command also provisions development database roles and builds alerts/indexes when their tables are empty. Use the migration guide and an isolated synthetic database; do not run it against an existing populated database as a routine deploy. Login identities are the existing environment-configured demo principals (`analyst` and optional `admin`), not database user rows. Set their password environment variables; no plaintext passwords or tokens are seeded.

## Local development

Copy `.env.example` to `.env`, choose local PostgreSQL and demo passwords, then run from the repository root:

```bash
docker compose up --build
```

The existing Compose setup starts PostgreSQL with pgvector, runs migrations, and starts the API and Vite development server. Open `http://localhost:5173` and `http://localhost:8000/docs`.

For separate native processes, install `backend/requirements-portal.txt` in the backend Python 3.12 environment, run `alembic -c backend/alembic.ini upgrade head`, and start `PYTHONPATH=backend python -m uvicorn app.main:app --reload --port 8000`. Run `npm ci && npm run dev` in `frontend`. Copy `frontend/.env.example` to `frontend/.env.local`; local development uses `VITE_API_BASE_URL=http://localhost:8000`. Set `DZ_REGULATORY_DENSE=0` to use lexical RAG without downloading the local BGE-M3 model.

## Validation and live URLs

Local checks:

```bash
cd frontend && npm ci && npm run build && npm run lint
cd ../backend && PYTHONPATH=. python -m pytest -q
```

The portal integration test requires an isolated PostgreSQL administrator connection because it clones the configured synthetic database. It uses a test provider and must not target a production database.

After deployment, verify:

- `https://backend-nuod.vercel.app/health` — process liveness.
- `https://backend-nuod.vercel.app/ready` — PostgreSQL, toolkit database, and document storage readiness.
- `https://backend-nuod.vercel.app/docs` and `/openapi.json` — API schema and Swagger.
- The frontend origin at `/login`, then authenticated dashboard, investigation, report PDF, refresh, and logout flows.

This repository change does not deploy projects or validate Vercel secrets. Check the actual deployed URLs after setting project variables. Vercel documents the current [FastAPI runtime](https://vercel.com/docs/frameworks/backend/fastapi), [function limits](https://vercel.com/docs/functions/limitations), [Python file bundling](https://vercel.com/docs/functions/runtimes/python), and [external rewrites](https://vercel.com/docs/routing/rewrites); plan limits and supported defaults can change.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `ModuleNotFoundError: langgraph` | Ensure the Backend project's Root Directory is `backend` so Vercel installs `backend/requirements.txt`; redeploy after changing it. |
| HTTP 404 | Confirm `backend/index.py` is the FastAPI entry and `frontend/vercel.json` forwards `/api/:path*` without removing the `/api` prefix. |
| HTTP 500 on startup | Inspect function logs; `/ready` requires configured external PostgreSQL, Groq, demo analyst password, object bucket, and CORS origin. |
| CORS or login failure | Use the exact HTTPS frontend origin in `CORS_ORIGINS`; keep the frontend proxy and `credentials: include`; verify `Secure` cookies and proxy `/api` path. |
| PostgreSQL connection failure | Use the provider's TLS URL and correct app role; check allowlists, pooler mode, and database region. Use a session pooler for checkpoints. |
| Checkpoint table missing | Run `scripts/setup_checkpoints.py` once using a schema-capable session-pooler DSN. The Vercel function does not run DDL. |
| RAG source PDF unavailable | Upload matching PDFs to the private bucket and confirm keys and SHA-256 against the database. Never change source bytes in place. |
| Dense retrieval fails | Keep `DZ_REGULATORY_DENSE=0` for lexical RAG, or configure the same BGE-M3 revision remotely. Do not substitute another vector model. |
| Function timeout | Each Vercel invocation is bounded; resume the persisted investigation. Use a durable worker deployment for workloads beyond the configured function limit. |
| Groq rate limit | Check backend logs and provider quota, wait for the bounded retry window, then resume the checkpointed investigation. |

Vercel deployment prepares the existing synthetic-data demonstration. This repository does not implement an enterprise identity provider/MFA or bank-specific data-processing approval; do not place real customer records or production banking data on the deployment without the institution's security, privacy, compliance, and vendor approvals.
