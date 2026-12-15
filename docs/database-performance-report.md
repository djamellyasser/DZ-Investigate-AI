# PostgreSQL performance report

The benchmark ran against the 100,000-transaction development release on PostgreSQL 16.16 in Docker Desktop. The Docker engine reported 12 CPUs and 8,196,468,736 bytes of RAM. PostgreSQL used 128 MB of shared buffers and 4 MB of work memory. The account was selected near the 80th percentile of transaction involvement.

Each statement ran once to warm the cache and then five times with `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`. The physical plans are for equivalent parameterized table queries. The times cover PostgreSQL execution, excluding client serialization and network latency. The application repository functions were tested separately.

| Query | Median ms | Range ms | Result rows | Observed indexes |
| --- | ---: | ---: | ---: | --- |
| 100 recent account transactions | 0.155 | 0.118–0.357 | 100 | `ix_transactions_receiver_time`, `ix_transactions_sender_time` |
| Six-month account history | 0.113 | 0.112–0.339 | 130 | `ix_transactions_receiver_time`, `ix_transactions_sender_time` |
| Customer accounts | 0.016 | 0.016–0.017 | 2 | `ix_accounts_customer` |
| Historical KYC | 0.045 | 0.043–0.185 | 1 | `ex_kyc_nonoverlapping_versions` |
| Monthly financial profiles | 0.018 | 0.016–0.035 | 6 | `financial_profiles_customer_id_profile_period_end_profile_p_key` |
| Direct counterparties | 0.268 | 0.209–0.467 | 27 | `ix_transactions_receiver_time`, `ix_transactions_sender_time` |
| Incoming and outgoing totals | 0.160 | 0.159–0.163 | 2 | `ix_transactions_receiver_time`, `ix_transactions_sender_time` |
| Account failed attempts | 0.057 | 0.057–0.091 | 2 | `ix_transactions_sender_time` |
| Global Internet failures | 12.070 | 10.519–13.115 | 1 | None |

The account-scoped failed-status lookup used the sender index and filtered by status. The global channel/status query scanned the transaction table. No dedicated status or channel index was added for this workload. The observations describe a single local dataset and warm-cache execution. Cold caches, write concurrency, remote latency, and production-sized data were outside this benchmark.

The [machine-readable plans](../data/reports/phase3/benchmark.json) include actual node timings, row counts and buffer observations.
