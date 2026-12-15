# Phase 2 enrichment methodology

The pipeline verifies the Phase 1 exports and ledger reconciliation, hashes the five operational files and original case file, and reads them as inputs. It writes five enrichment tables and PDF samples under `data/enriched/`. Expected evidence and case annotations go to `evaluation/enriched_cases/`. No generated record represents real Algerian banking activity.

## Reproduce

Run from the repository root using Python 3.12 with the Phase 1 release already present.

```bash
python -m pip install -r backend/requirements-enrichment.txt
python scripts/enrich_dataset.py
python scripts/validate_enriched_dataset.py
python scripts/analyze_enriched_dataset.py
python -m pytest -q backend/tests
```

Install `backend/requirements.txt` as well when running the full Phase 0 regression suite in a fresh environment. Set `RUN_POSTGRES_INTEGRATION=1` only when the existing Phase 0 PostgreSQL test service is available. For an independent repeat use `--output` and `--evaluation` with separate directories. Generation uses seed 42 by default and separate deterministic Python random streams seeded by NumPy, plus seeded Faker for fictional employer codes. Phase 1 files are read-only throughout generation.

## Ledger-derived observations

A monthly snapshot covers a calendar month, clipped to the Phase 1 release. It becomes available the following day. When monthly mode is disabled, one summary covers the original window. A transaction counts once per customer even when both endpoints are owned by that customer. Own transfers are tracked separately and excluded from incoming and outgoing monetary totals and typical transaction amounts. Completed movements alone enter money totals, salary frequencies, counterparty counts, and channel and category rankings. Failed and rejected attempts retain separate counters. Ratios and even medians round to the nearest centime or count with ties rounded upward. In a multi-month profile the denominator is the number of eligible calendar months, including eligible partial months. Coverage days and history status expose incomplete histories. Zero observed flow and unobserved coverage have separate meanings.

Transaction references show which attempts support a snapshot. Recurrence looks backward from the period end within Phase 1. An income source recurs when observed in two different months. A counterparty recurs when observed in at least two completed movements. A null ledger endpoint is outside the observed ledger and supplies no counterparty identity.

## Point-in-time and provenance

The explicit default release date is June 30, 2025. KYC validity uses inclusive starts and exclusive ends. The document and complaint registry stores event dates, while `view_at` helpers hide unsubmitted content, later verification results, later KYC reviews, and later complaint resolutions. Date-level views represent the end of the selected local day. Historical consumers must use the projected views or equivalent filters when reading full-release Parquet files. A document expires after its expiration date. Evaluation references are validated at the case investigation timestamp, and no profile snapshot is referenced before its availability date.

Operational generation does not take evaluation labels as input. A separate step joins the original cases to eligible facts. Matching fictional sale receipts and differing fictional customer statements are stored as structured supplemental evidence inside the isolated case export. There is no operational evaluation flag or expected outcome. Source fields identify simulated declarations, documents, verification, complaints and account metadata, or derived Phase 1 calculations. Public statistics remain in the Phase 1 source registry. Phase 2 applies no new public statistical estimates.
