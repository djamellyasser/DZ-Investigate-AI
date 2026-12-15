# Phase 5 investigation toolkit

The toolkit is an internal, deterministic service for synthetic DZ-BankSim evidence. A trusted application creates a context from an existing alert and an authorized identity. The centralized registry validates signed scope, permitted capabilities, Pydantic arguments and output contracts before returning JSON-compatible results. Each read runs in a read-only PostgreSQL transaction with a database statement timeout. No provider call is needed.

```mermaid
flowchart LR
    App["Trusted application"] --> Context["Sealed investigation context"]
    Context --> Registry["Registry and typed tool contracts"]
    Registry --> Reads["Restricted historical read functions"]
    Registry --> Draft["Dedicated draft save function"]
    Reads --> Facts["Scoped operational evidence"]
    Draft --> Version["Draft revision and idempotency checks"]
```

The alert monitoring timestamp supplies the default exclusive cutoff. Transaction timestamps are precise instants. Date-only records become available after their local day ends. The reader uses the prior completed Africa/Algiers day for document submissions, reviews, complaints, and financial snapshots. Source granularity cannot recover within-day event ordering. Alert workflow status is shown when OPEN and otherwise withheld without a historical status log.

The default demonstration is read-only. Draft persistence uses a separate transaction and a writer group that can execute a single approved save function. It updates only the isolated draft table. Existing alert and investigation rows remain inputs. Observations remain draft text and factual checks do not determine misconduct.

## Reproduce

From the repository root, use the existing Phase 4 release and Python 3.12.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-enrichment.txt
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --wait database
(cd backend && alembic upgrade head)
docker compose exec -T database sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < scripts/configure_toolkit_access.sql
python scripts/run_phase5.py
python scripts/test_investigation_tools.py
python scripts/validate_investigation_tools.py
python scripts/benchmark_investigation_tools.py
RUN_PHASE5_POSTGRES=1 RUN_PHASE4_POSTGRES=1 RUN_PHASE3_POSTGRES=1 RUN_POSTGRES_INTEGRATION=1 python -m pytest -q backend/tests
```

Read-only reports appear under `data/reports/phase5/`. Future application code may use the registry's schema catalog as a function-calling contract. Production identity verification, analyst authorization, draft assessment, and audit policy are separate from this local trusted-context mechanism.
