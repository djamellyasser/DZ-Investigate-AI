# Phase 5 validation

PostgreSQL migration `0008_investigation_toolkit` is applied. The registry published 14 schemas. Twelve read-only tools and one draft writer are operational. Regulatory search returns `unavailable`.

## PostgreSQL demonstrations

| Rule | Existing alert | Independently verified observation | Scoped references audited |
| --- | --- | --- | ---: |
| R01 | `DZ-ALT-04ccce8fbb7cfa1b39d04dc6` | amount_centimes = 15,815,817 | 245 |
| R09 | `DZ-ALT-0cce08360b8cf2376992084e` | complaint_count = 1 | 41 |
| R10 | `DZ-ALT-09aef5e15f6d622d471b242f` | receipts_centimes = 21,648,890 | 238 |

## Integrity and regression tests

- All 100 alerts remained open and matched the before-run fingerprint. The 100,000 ledger rows and account rows matched their before-run fingerprints. Independent reconciliation returned zero centimes. The operational database contained zero drafts and zero investigations.
- All 524 scoped references resolved. The demonstration used operational data and made no LLM calls.
- The PostgreSQL integration and existing regression suite passed 58 tests. Draft creates, exact retries, revision transitions, and rollback were exercised in a disposable database.
- Historical boundary and access controls reported below.

**Access checks**

- modified context denied — True
- raw ledger and draft denied — True
- unauthorized scope denied — True

**Temporal checks**

- True

## Local PostgreSQL timings

Wall-clock timings include tool dispatch, database round trips and response serialization. The benchmark used the local development release and three repetitions per read path. P95 estimates from these samples describe this run only. Statement counts exclude setup of the restricted session. Draft persistence used one creation and three exact retries on a disposable PostgreSQL database.

| Operation | Min ms | Median ms | P95 ms | Repetitions | Records | SQL statements |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `build_transaction_graph` | 8.073 | 8.782 | 9.364 | 3 | 24 | 1 |
| `calculate_statistics` | 8.649 | 9.294 | 10.924 | 3 | 26 | 1 |
| `compare_activity` | 63.063 | 68.476 | 83.776 | 3 | 559 | 2 |
| `complete_three_alert_demonstration` | 472.607 | 506.196 | 518.087 | 3 | 48 | — |
| `financial_profile_references` | 6.808 | 6.911 | 7.557 | 3 | 10 | 3 |
| `get_account_details` | 7.033 | 7.405 | 8.215 | 3 | 1 | 2 |
| `get_alert` | 15.153 | 16.563 | 17.712 | 3 | 1 | 2 |
| `get_customer_complaints` | 3.534 | 4.348 | 5.292 | 3 | 0 | 1 |
| `get_customer_profile` | 7.697 | 8.609 | 11.816 | 3 | 1 | 4 |
| `get_financial_profile` | 4.327 | 4.704 | 4.907 | 3 | 5 | 2 |
| `get_kyc_documents` | 5.391 | 6.389 | 6.415 | 3 | 4 | 3 |
| `get_related_accounts` | 8.610 | 10.027 | 10.033 | 3 | 12 | 1 |
| `get_transactions` | 7.370 | 7.650 | 8.253 | 3 | 10 | 1 |
| `regulations_unavailable` | 0.062 | 0.068 | 0.134 | 3 | 0 | 0 |
| `save_investigation` | 10.352 | 11.593 | 26.599 | 4 | 1 | — |
| `verify_evidence` | 2.541 | 3.256 | 4.923 | 3 | 1 | 1 |
| `verify_rule_observation` | 6.496 | 8.495 | 9.830 | 3 | 1 | 2 |
| `verify_transaction_count` | 4.917 | 5.350 | 6.854 | 3 | 10 | 1 |

The machine-readable results are in `data/reports/phase5/`. The executed notebook is in `notebooks/04_investigation_toolkit_demo.ipynb`.

Date-only records become visible after their recorded day in Africa/Algiers. The toolkit is internal and uses trusted development identity and scope. Evidence verification supports structured claims and a defined subset of independently reproducible monitoring observations. Graph traversal expands only authorized accounts.
