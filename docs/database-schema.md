# Banking schema

Original synthetic IDs are primary keys. PostgreSQL stores money as signed 64-bit integer centimes. Aggregate queries use PostgreSQL exact numeric sums. `timestamptz` preserves instants, and the repositories use Africa/Algiers when applying date-only source rules. Neither amounts nor account balances are re-derived for storage. Null debit or credit accounts represent external counterparties.

## Migrations

| Revision | Purpose |
| --- | --- |
| `0001_enable_vector` | Existing pgvector setup |
| `0002_banking` | Operational and future tables, indexes, and related-transaction checks |
| `0003_historical_reads` | Restricted point-in-time functions |
| `0004_import_lock` | Serialization and write locks available to the controlled loader |
| `0005_ledger_write_guard` | Append-only protection for transactions |

Allembic creates the schema from versioned DDL. SQLAlchemy metadata maps the same schema. The KYC exclusion constraint uses the trusted `btree_gist` extension. Downgrade removes only Phase 3 structures on an empty schema. Its table migration refuses to remove data if any Phase 3 table has rows. The shared extensions are retained when leaving Phase 3.

## Database constraints

- Operational primary keys, required values, status constraints, positive transaction amounts, nonnegative snapshot amounts and balances, and chronological date checks.
- No overlapping KYC validity ranges for the same customer. The current flag agrees with the open-ended range.
- Financial profile period uniqueness and typed transaction references with preserved order. Repeated references within one profile and reference type are disallowed.
- Composite keys enforce ownership of account profiles, documents and complaints, merchant settlement, and declared KYC versions referenced by a financial profile.
- Triggers require a linked document or complaint transaction to involve its account and precede its source event date. Transaction update, delete and truncate are blocked.
- Foreign keys restrict deletion. No cascade removes financial history.

The application validates transaction rail capability, original registration and opening relationships, completed-movement balances, the normalized financial reference contents and source periods, document payload consistency, PDF hashes and watermarks, and manifest identity. These checks use the frozen input release and exact bidirectional row comparison. Owner operations can still change most non-ledger rows. A subsequent import detects that drift and aborts.

## Indexes

Incoming and outgoing account history use separate account/timestamp/ID indexes. Global chronology and merchant lookups have dedicated indexes. Accounts index customer and institution. KYC indexes customer and validity start. Financial period uniqueness starts with customer and period end and supports period ordering without another equivalent index. Documents index customer/submission and linked transaction. Complaints index customer/submission. Financial references index transaction ID for reverse lookup.

Status and channel remain filter columns. The benchmark compares account-scoped status filtering and an unscoped channel/status query with the current index set.
