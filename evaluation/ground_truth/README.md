# DZ-BankSim evaluation ground truth

`investigation_cases.parquet` is generated here by `python scripts/generate_dataset.py`. It contains fictional case evidence and expected review behavior. Keep it separate from operational transaction inputs. Use `transaction_id` to look up supporting operational rows during evaluation.

The five categories exercise routine activity, unusual activity with a legitimate explanation, activity with unverified provenance, missing evidence, and contradictory evidence. They are evaluation categories rather than adjudicated outcomes.
