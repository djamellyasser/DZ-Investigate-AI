# Investigation tool catalog

| Tool | Scoped purpose | Source and cutoff |
| --- | --- | --- |
| `get_alert` | Alert, reasons, rule observations, normalized evidence | Existing alert effective at its monitoring cutoff. Requires scope covering the customer's relevant accounts. |
| `get_customer_profile` | Demographics, declarations, account links and available snapshot IDs | Phase 1 customer, historic KYC and authorized account list. |
| `get_account_details` | Institution, authorized owner, historical balance, profile and merchants | Historical account plus completed ledger movements. Late account profile reviews are withheld. |
| `get_transactions` | Filtered account or customer history | Half-open transaction interval, stable descending timestamp and ID cursor. Customer scope uses the authorized account subset. |
| `calculate_statistics` | Counts, monetary distributions, flows, counterparties and time grouping | Complete approved period scan with exact centime arithmetic. |
| `compare_activity` | Earlier baseline and recent observation | Separate non-overlapping scans using the same formulas. Duration-normalized rate comparisons. |
| `get_financial_profile` | Monthly snapshot headers and ordered reference pages | Available Phase 2 profiles and Phase 3 normalized transaction associations. Full owner account scope is required. |
| `get_related_accounts` | Direct or bounded indirect completed relationships | Batched directed ledger movements. Traversal stops at foreign boundary accounts. |
| `build_transaction_graph` | JSON nodes and completed-transaction edges | Bounded data only. External endpoints remain null and carry a side label. |
| `get_kyc_documents` | Applicable KYC, submitted documents, known missing requests | Phase 3 masked document projection and request facts. Text is untrusted. |
| `get_customer_complaints` | Scoped complaint history | Date-only submission and masked resolution. |
| `verify_evidence` | Independent checks of supported factual claims | Operational records, completed ledger replay, and explicit supported monitoring observables. |
| `save_investigation` | Draft append or revision | Explicit writer capability, independently resolved evidence, and optimistic revision checks. |
| `search_regulations` | Future regulatory passage contract | Returns `unavailable` until Phase 6. |

Each tool has a unique registered name, permission, description, input schema, and output schema. The MIME-compatible JSON contracts are emitted in [schemas.json](../data/reports/phase5/schemas.json). The [executed notebook](../notebooks/04_investigation_toolkit_demo.ipynb) shows real read-only outputs for three alerts. The [schema guide](tool-input-output-schemas.md) explains shared error and limit semantics.
