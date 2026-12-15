# Phase 4 validation

Monitoring run `DZ-MON-34d0233f3bc690c17079899b` used the June 2025 observation period.
Alembic is at `0007_monitoring_indexes`. The metadata drift check passed.

| Count | Actual |
| --- | ---: |
| Accounts | 1,500 |
| Customers | 1,000 |
| June transaction attempts | 17,201 |
| Earlier attempts loaded | 82,799 |
| Triggered rule hits | 999 |
| Hits removed by grouping | 178 |
| Grouped observations | 821 |
| Groups outside the demonstration batch | 721 |
| Persisted alerts | 100 |
| Inserts on deterministic replay | 0 |

Technical priority totals were **24 HIGH** and **76 MEDIUM**. LOW and CRITICAL are supported and neither appears in this selected batch.

| Rule | Triggered candidates | Selected hits | Primary alert type count | Rule execution seconds |
| --- | ---: | ---: | ---: | ---: |
| R01 | 373 | 69 | 32 | 0.269 |
| R02 | 14 | 1 | 1 | 0.433 |
| R03 | 2 | 1 | 1 | 0.184 |
| R04 | 15 | 1 | 0 | 0.382 |
| R05 | 12 | 4 | 4 | 0.264 |
| R06 | 116 | 1 | 0 | 0.245 |
| R07 | 58 | 1 | 1 | 0.334 |
| R08 | 299 | 46 | 1 | 0.489 |
| R09 | 24 | 24 | 24 | 0.135 |
| R10 | 86 | 41 | 36 | 0.224 |

## Performance

| Stage | Seconds |
| --- | ---: |
| Batched operational extraction | 2.009 |
| Baseline and features | 4.353 |
| Complete engine | 9.739 |
| Persistence | 2.466 |
| Batch and evidence retrieval | 0.219 |
| End-to-end command | 14.848 |

These are first-run Python monotonic wall-clock observations on the local PostgreSQL Docker development stack, including competing test activity. The run completed at revision 0006. Revision 0007 added evidence indexes and the standalone validator rechecked the same batch.

## Integrity and sensitivity

- PostgreSQL evidence validation found zero transaction errors, zero source-reference errors and zero incomplete alerts.
- An independent Phase 3 comparison after monitoring found **0 centimes** of ledger difference and zero account mismatches. All 85 operational source Parquet and PDF hashes matched their pre-run values.
- A deterministic replay inserted zero alerts and left one registered run. Disposable tests verified rollback, restricted database privileges, reuse across a versioned configuration, and preservation of an analyst status.
- The monitoring connection used the restricted writer group. Operational queries accessed the approved database functions and monitoring tables. Evaluation files and labels were outside this path.
- A 5,000 basis point increase in the R01 ratio floor changed total candidates from 999 to 916 in a read-only sensitivity run.
- **53 tests passed**, including the PostgreSQL integrations for Phases 0, 3 and 4.

Actual figures and more distributions are in the [analysis](../data/reports/phase4/analysis.md). The [original timing report](../data/reports/phase4/first-run.json), [post-commit validation](../data/reports/phase4/validation.json), and [replay report](../data/reports/phase4/monitoring.json) contain the full machine-readable measurements.
