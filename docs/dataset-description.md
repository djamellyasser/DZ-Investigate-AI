# DZ-BankSim

DZ-BankSim is a fictional account and transaction ledger inspired by payment activity in Algeria. It is intended for testing data processing, evidence retrieval, and future analyst review. All identities, institutions, merchants, relationships, and movements are simulated. A name can coincide with a real name by chance. No Algerian bank supplied or validated these records.

The default release models 1,000 customers, 1,500 accounts, 10 institutions, 200 merchants, and 100,000 transaction attempts across January through June 2025. Fifteen wilayas appear in the customer population. Profiles use Arabic or French transliterations and cover salaried employees, independent workers, merchants, small enterprise operators, students, retirees, and other individuals.

The five Parquet files under `data/synthetic/` are the operational dataset. `evaluation/ground_truth/investigation_cases.parquet` has separate fictional case evidence and review expectations. Its transaction IDs reference the operational ledger. The cases represent routine activity, unusual activity with a legitimate explanation, activity requiring more investigation, missing evidence, and conflicting evidence. The expectations describe investigation reasoning and uncertainty. They have no legal or diagnostic standing.

## Reproduce the default release

Create a Python 3.12 environment. Then run these commands at the repository root.

```bash
python -m pip install -r backend/requirements-data.txt
python scripts/generate_dataset.py
python scripts/validate_dataset.py
python scripts/analyze_dataset.py
python -m pytest -q backend/tests/data_pipeline
```

Edit `configs/dataset_config.yaml` to change the seed, observation window, entity counts, segment weights and incomes, merchant mix and spend factors, usage assumptions, failure probabilities, or evaluation counts. Use `--config` for an alternate YAML. Use `--output`, `--reports`, `--evaluation`, and `--quality-report` together when producing a separate run. Generation uses the CPU and requires no IBM AMLworld data or LLM access.

See the [data dictionary](data-dictionary.md), [methodology](generation-methodology.md), [statistical sources](statistical-sources.md), and [generated quality report](data-quality-report.md).
