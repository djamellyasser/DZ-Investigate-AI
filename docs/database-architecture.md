# Phase 3 database architecture

PostgreSQL 16 stores the imported DZ-BankSim operational release in `banking`. The existing FastAPI health endpoint, SQLAlchemy engine, Alembic version table, and pgvector installation remain in use. `banking_read` contains parameterized historical functions. Documents retain portable relative paths to their original PDF files.

```mermaid
erDiagram
    INSTITUTIONS ||--o{ ACCOUNTS : services
    CUSTOMERS ||--o{ ACCOUNTS : owns
    ACCOUNTS ||--o{ MERCHANTS : settles
    ACCOUNTS o|--o{ TRANSACTIONS : sends
    ACCOUNTS o|--o{ TRANSACTIONS : receives
    MERCHANTS o|--o{ TRANSACTIONS : settles
    CUSTOMERS ||--o{ KYC_PROFILES : declares
    CUSTOMERS ||--o{ FINANCIAL_PROFILES : has
    KYC_PROFILES o|--o{ FINANCIAL_PROFILES : informs
    FINANCIAL_PROFILES ||--o{ FINANCIAL_PROFILE_TRANSACTIONS : cites
    TRANSACTIONS ||--o{ FINANCIAL_PROFILE_TRANSACTIONS : referenced
    ACCOUNTS ||--o| ACCOUNT_PROFILES : describes
    INSTITUTIONS ||--o{ ACCOUNT_PROFILES : authorizes
    CUSTOMERS ||--o{ DOCUMENTS : supplies
    ACCOUNTS o|--o{ DOCUMENTS : relates
    TRANSACTIONS o|--o{ DOCUMENTS : supports
    CUSTOMERS ||--o{ CUSTOMER_COMPLAINTS : submits
    ACCOUNTS ||--o{ CUSTOMER_COMPLAINTS : concerns
    TRANSACTIONS o|--o{ CUSTOMER_COMPLAINTS : references
    ACCOUNTS ||--o{ ALERTS : concerns
    TRANSACTIONS o|--o{ ALERTS : triggers
    ALERTS ||--o{ INVESTIGATIONS : leads_to
    USERS o|--o{ INVESTIGATIONS : assigned
    INVESTIGATIONS ||--o{ EVIDENCE : records
    INVESTIGATIONS ||--o{ AGENT_RUNS : tracks
    INVESTIGATIONS ||--o{ REPORTS : drafts
    USERS o|--o{ REPORTS : reviews
```

The account-profile tuple also constrains its customer. Audit logs retain typed actor and resource references without polymorphic foreign keys. Import receipts record one release fingerprint, checksums, timestamp and table counts. Audit and investigation tables are schema groundwork. Authentication, retention controls, evidence normalization, alert generation and report rendering are future extensions.

See [schema rules](database-schema.md), [columns](database-data-dictionary.md), and [access boundaries](database-access-control.md).
