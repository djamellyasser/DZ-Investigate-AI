# Database import guide

The default source is the existing Phase 1 and Phase 2 release from this workspace. Run these commands at the repository root with a Python 3.12 environment.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-enrichment.txt
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --wait database
python scripts/run_phase3.py
python scripts/validate_database.py
python scripts/benchmark_database.py
```

The existing private `.env` supplies database connection settings. The local Compose override publishes PostgreSQL on loopback for the Python commands. For explicit migration and import, run the following.

```bash
cd backend
alembic upgrade head
cd ..
python scripts/import_banking_data.py
```

The loader matches the Phase 1 and Phase 2 manifests and permits only ten specifically named operational Parquet files and the PDF paths referenced by those files. It validates both source contracts, accounting, document integrity, and source hash stability. Evaluation directories are not opened by the importer and are not added to Compose mounts.

PostgreSQL COPY fills transaction-local staging tables. The importer inserts institutions, customers, accounts, merchants, transactions, KYC, financial profiles, account profiles, documents, complaints, and financial transaction references in that order. It compares each target table in both directions against staging, independently replays balance totals, checks the historical boundary, and writes one import receipt. Failure rolls back all imported rows. A repeat verifies the same row contents and receipt and inserts zero rows. A different source or drift in the database fails without overwriting the existing release.

The CLI writes results to `data/reports/phase3/`. A clean environment needs the original local Parquet artifacts and their manifests. These commands do not regenerate them. The authorized development database remains populated after validation.
