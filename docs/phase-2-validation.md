# Phase 2 validation

The default seed-42 release uses an explicit as-of date of June 30, 2025. Validation read the exported Parquet and PDF files and the unchanged Phase 1 ledger.

| Check | Verified result |
| --- | --- |
| KYC coverage | 1,000 current profiles and 341 historical versions |
| Monthly financial coverage | 6,000 snapshots, all with observed history |
| Account metadata | 1,500 accounts matched the original customer and institution |
| Documents | 4,000 registry rows and 75 PDFs |
| Complaints | 250 records |
| Evaluation | 50 original cases enriched and 20 supplemental records in the isolated export |
| Referential and temporal checks | Zero validation exceptions |
| Original files | All five original operational Parquet hashes and the original evaluation hash matched before and after |
| Original accounting | Balance replay reconciled to zero centimes |
| Isolation | No evaluation IDs or annotation fields appeared in operational outputs |
| Repeat generation | Five operational Parquet files, the isolated case Parquet, and 75 PDFs matched byte for byte |
| Automated regression | 35 tests passed with the optional Phase 0 PostgreSQL integration enabled |
| Analysis | Notebook executed on the published release and three figure files were generated |

The standalone [quality report](../data/enriched/quality-report.md) lists data-derived counts and exceptions. The [manifest](../data/enriched/enrichment_metadata.json) records the hashes and effective configuration. The [methodology](enrichment-methodology.md) gives the reproduction commands and point-in-time interpretation.
