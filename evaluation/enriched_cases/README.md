# Isolated Phase 2 evaluation cases

Run `python scripts/enrich_dataset.py` to generate `enriched_cases.parquet`. The identifiers match the original Phase 1 evaluation set. The enriched cases include fictional alternative explanations, point-in-time evidence references, and evaluation-only supporting records. Keep this directory outside operational consumers. The aggregate notebook displays coverage counts without exposing case-level answers.
