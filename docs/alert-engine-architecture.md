# Phase 4 alert engine

The engine is an experimental transaction monitoring simulation for synthetic Algerian financial data. Professional banking compliance teams have not validated these rules. Alerts are factual review prompts and leave all decisions to humans.

```mermaid
flowchart LR
    Ledger["PostgreSQL operational ledger"] --> Reads["Restricted monitoring functions"]
    KYC["Point-in-time KYC, complaints and snapshots"] --> Reads
    Reads --> Features["Batched features and earlier baselines"]
    Features --> Rules["Ten deterministic rules"]
    Rules --> Groups["Evidence overlap grouping and selection"]
    Groups --> Writer["Append-only monitoring writer"]
    Writer --> Runs["Monitoring runs and alert evidence"]
```

Revision `0006_monitoring` adds monitoring columns to the existing `banking.alerts` table. It adds `monitoring_runs`, `monitoring_run_alerts`, `alert_rule_hits`, `alert_transactions`, and `alert_source_references`. Run and alert IDs are stable. Rule results retain comparison values, periods, reasons, data availability and limitations. Transaction references have foreign keys and observation, baseline or context roles. Typed source references point to exactly one original customer, account, KYC version, financial profile, complaint or supporting document.

Revision `0007_monitoring_indexes` indexes alert evidence lookups and the transaction reverse reference.

The monitoring role executes vetted functions in `monitoring_read` and can select from and insert into the six monitoring-owned tables. It has no raw financial table grants or update/delete privileges on alerts. The migration preserves the Phase 3 ledger guard and uses its historical KYC function. Investigations and agent runs are separate tables. Operational monitoring never loads evaluation files.

## Execution

From the repository root in Python 3.12, use the existing Phase 3 PostgreSQL release.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-enrichment.txt
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --wait database
(cd backend && alembic upgrade head)
docker compose exec -T database sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < scripts/configure_monitoring_access.sql
python scripts/generate_alerts.py --dry-run
python scripts/run_phase4.py
python scripts/validate_alerts.py
python scripts/analyze_alerts.py
RUN_PHASE4_POSTGRES=1 RUN_PHASE3_POSTGRES=1 RUN_POSTGRES_INTEGRATION=1 python -m pytest -q backend/tests
```

The local administrator can switch to the non-login group. A separate deployment login may be provisioned through environment configuration using `MONITORING_DATABASE_URL` and membership in `dz_monitoring_writer`. The CLI always switches to that group. Use an alternate YAML with `--config`. Validation and analysis accept `--run-id`. Reports appear in `data/reports/phase4/`.

Dry runs use a PostgreSQL read-only transaction. Persists use one transaction with an advisory lock, database evidence validation and ledger fingerprint comparison. A failure rolls back the entire write. Repeatable-read transactions may need to be retried if a concurrent run commits while they wait. The monitoring writer has no permission to overwrite analyst status. The downgrade guard refuses to remove populated monitoring storage.
