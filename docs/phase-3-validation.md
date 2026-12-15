# Phase 3 validation

PostgreSQL 16.16 and pgvector 1.0.0 were live. Alembic reached `0005_ledger_write_guard` and `alembic check` detected no metadata drift. A clean disposable database was upgraded, downgraded while empty, and upgraded again. The downgrade guard rejected a populated disposable database.

| Banking table | Imported rows |
| --- | ---: |
| `account_profiles` | 1,500 |
| `accounts` | 1,500 |
| `customer_complaints` | 250 |
| `customers` | 1,000 |
| `documents` | 4,000 |
| `financial_profile_transactions` | 499,855 |
| `financial_profiles` | 6,000 |
| `institutions` | 10 |
| `kyc_profiles` | 1,341 |
| `merchants` | 200 |
| `transactions` | 100,000 |

The first database transaction took **32.329 seconds**, including staging, COPY, target inserts, exact row comparison, ledger reconciliation and historical probes. File loading and migration time were outside that measurement. The unchanged run took **6.662 seconds** in PostgreSQL, or **17.770 seconds** end to end, and inserted zero rows.

Standalone validation measured **176,496,640 bytes** for banking tables, indexes and TOAST and **261,078,039 bytes** for the whole database. PostgreSQL sizes vary with maintenance and transient activity.

- Exact bidirectional row comparison passed for all operational tables and normalized references. The 75 referenced PDFs passed path, content and watermark verification.
- 1,000 current and 341 historical KYC rows matched the source. Transaction statuses were 95,738 completed, 3,184 rejected and 1,078 failed.
- Balance reconciliation yielded zero centimes of difference and zero account mismatches.
- Historical transaction, document, KYC, complaint and snapshot checks passed 195 sampled assertions against the source semantics.
- Both source manifests verified. The original and enriched Parquet files and both isolated case files retained their hashes. No evaluation rows or columns were imported. All seven future infrastructure tables contained zero rows.
- Restricted reader and importer behavior passed on PostgreSQL. The reader could execute approved point-in-time queries and could not read the raw ledger. The importer could stage and validate records and could not update a customer.
- 38 automated tests passed with the disposable Phase 3 and Phase 0 PostgreSQL integrations enabled. The test suite verified late rollback, duplicate prevention, rejection of database drift, and protected downgrade.

Reports are available in [first-import.json](../data/reports/phase3/first-import.json), [database-validation.json](../data/reports/phase3/database-validation.json), and [standalone-validation.json](../data/reports/phase3/standalone-validation.json). See the [performance report](database-performance-report.md) for measured queries.
