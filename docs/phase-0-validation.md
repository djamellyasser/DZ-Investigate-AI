# Phase 0 validation

Run `pytest` from `backend/` and `npm run lint` followed by `npm run build` from `frontend/`. Automated provider tests use HTTP mocks.

From the repository root, copy `.env.example` to `.env` and set the database password and URL before starting Compose.

```bash
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose exec backend alembic current
docker compose exec database psql -U investigator -d dz_investigate -c "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
curl http://localhost:8000/api/health
curl http://localhost:8000/api/health/database
curl http://localhost:8000/api/info
```

Adjust the database role, database name, and API port if customized. Windows users can invoke `curl.exe`. The database query returns a vector version and Alembic shows `0001_enable_vector` at head.

Run the optional PostgreSQL integration test against a prepared database by setting `TEST_DATABASE_URL` to a reachable SQLAlchemy PostgreSQL URL and executing `pytest -m integration` in `backend/`. For the Compose network, run `docker compose exec backend sh -c 'RUN_POSTGRES_INTEGRATION=1 pytest -p no:cacheprovider -m integration'` from a POSIX shell.

Open the frontend, verify that backend and PostgreSQL report operational, and use **Refresh statuses**. With an empty key the provider card reports **Not configured**. To test a real provider request, set `GROQ_API_KEY` and recreate the backend. Click **Test LLM connection** or run `curl -X POST http://localhost:8000/api/health/llm`. A successful result reports the configured provider and model.

## Implementation verification

- Docker Compose configuration passed with both default and alternate ports. The full stack built and all three services reached healthy status on the alternate ports. PostgreSQL stayed internal to the Compose network.

- Python 3.12, 12 tests passed with the optional PostgreSQL test enabled. Running the suite without a database URL passed 11 tests and skipped the integration test.
- PostgreSQL 16.16 reported pgvector 1.0.0 and Alembic revision `0001_enable_vector` at head. The public schema contained only `alembic_version`.
- During a controlled database outage, `/api/health/database` returned 503 while the liveness endpoint returned 200. The database endpoint recovered after PostgreSQL restarted.
- Frontend lint and production build passed. Chromium verified the Compose frontend against live API and database statuses, version display, mobile width, refresh behavior, and an explicit LLM request returning a safe missing-key error. The browser test supplied configured metadata only for the button interaction.
- The live Groq request requires a valid API key. Automated tests verified successful and failed provider responses with mocked HTTP calls.

## Connectivity repair verification

The native backend now connects through the loopback-only database port from `docker-compose.local.yml`. The Compose backend uses the service hostname and internal port. Both modes use the same database volume. Apply the existing migration with `alembic upgrade head` when running the API natively.

A live browser check confirmed that the API and database report Operational, refresh sends no Groq POST, and clicking **Test LLM connection** with a configured key sends one request. The live Groq test returned HTTP 200. The Python 3.12 suite passed all 16 tests with integration enabled. PostgreSQL 16.16 reported pgvector 1.0.0 and Alembic at head. Frontend lint and the production build passed.

A separate Python 3.12 backend image built from cached wheels passed all 16 tests on the Compose network and reported Alembic at head. The network-only dependency rebuild was stopped after the cached-wheel build passed.
