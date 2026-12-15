# Algerian regulatory research architecture

The internal Phase 5 registry now exposes historical regulatory search and structured citation verification. Regulatory PDF ingestion, search and optional generation use separate entry points. The research corpus resides in `regulatory`; the toolkit role can execute approved functions in `regulatory_read`. Ingestion uses a separately authorized database connection with corpus write permissions. Evaluation files are loaded only by offline evaluation commands.

```mermaid
flowchart LR
    Registry[Official source registry] --> PDFs[Immutable PDF bytes and manifest]
    PDFs --> Extract[Page text and legal structure]
    Extract --> Index[Regulatory PostgreSQL schema]
    Index --> Read[Restricted retrieval functions]
    Context[Sealed investigation context] --> Read
    Read --> Cite[Verified page and passage references]
```

Qualified legal or compliance review is required before use with actual institutions, customers or regulatory decisions.

## Reproduce on the existing Phase 5 development database

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0+cpu
python -m pip install -r backend/requirements-regulatory.txt
(cd backend && alembic upgrade head)
docker compose exec -T database sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < scripts/configure_regulatory_access.sql
python scripts/download_regulations.py
python scripts/run_phase6.py --fetch-model
python scripts/ingest_regulations.py
python scripts/validate_regulatory_rag.py
python scripts/evaluate_regulatory_retrieval.py --split held_out
python scripts/benchmark_regulatory_rag.py
RUN_POSTGRES_INTEGRATION=1 RUN_PHASE3_POSTGRES=1 RUN_PHASE4_POSTGRES=1 RUN_PHASE5_POSTGRES=1 RUN_PHASE6_POSTGRES=1 python -m pytest -q backend/tests
jupyter nbconvert --execute --to notebook --inplace notebooks/05_regulatory_rag_evaluation.ipynb
```

The registry accepts an explicitly preloaded encoder from trusted application code. A registry without one uses lexical search immediately. When a model cannot load, the CLI records the error category and continues in lexical mode. Use one common Hugging Face cache for ingestion, evaluation, and internal service processes. `--lexical-only` provides an intentional fallback. Optional grounded generation is disabled by default and takes eligible passages and a regulatory question only. It validates returned citation identifiers and abstains on invalid output.
