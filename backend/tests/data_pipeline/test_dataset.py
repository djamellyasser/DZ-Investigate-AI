import json
from collections import Counter
from datetime import timedelta

import pytest

pa = pytest.importorskip("pyarrow", reason="Install backend/requirements-data.txt for DZ-BankSim tests")

from app.data_pipeline.accounting import Ledger
from app.data_pipeline.behavior_engine import window
from app.data_pipeline.config import DatasetConfig, load_config
from app.data_pipeline.exporter import EVALUATION_SCHEMA, SCHEMAS, read_tables, write_parquet
from app.data_pipeline.pipeline import generate
from app.data_pipeline.validation import validate


@pytest.fixture(scope="module")
def config():
    return load_config().model_copy(update=dict(customers=45, accounts=65, merchants=20,
                                                transactions=2600, history_months=3))


@pytest.fixture(scope="module")
def result(config):
    return generate(config)


def test_reproducibility_and_seed(config, result):
    tables, cases = result
    duplicate, duplicate_cases = generate(config)
    changed, _ = generate(config.model_copy(update={"random_seed": config.random_seed + 1}))
    assert all(table.equals(duplicate[name], check_metadata=True) for name, table in tables.items())
    assert cases == duplicate_cases
    assert not tables["customers"].equals(changed["customers"])


def test_complete_accounting_and_relationships(config, result):
    tables, _ = result
    report = validate(tables, config)
    assert report["valid"], report["errors"]
    assert report["row_counts"] == {"institutions": config.banks, "customers": config.customers,
                                    "accounts": config.accounts, "merchants": config.merchants,
                                    "transactions": config.transactions}
    assert report["reconciliation"]["difference_minor"] == 0
    tx = tables["transactions"].to_pylist()
    assert all(window(config)[0] <= item["timestamp"] < window(config)[1] for item in tx)
    assert all(item["amount_dzd"] > 0 for item in tx)
    assert set(tables["customers"]["wilaya"].to_pylist()) == {
        "Alger", "Oran", "Constantine", "Saida", "Sidi Bel Abbès", "Tlemcen", "Blida",
        "Sétif", "Annaba", "Béjaïa", "Batna", "Ouargla", "Tizi Ouzou", "Mostaganem", "Mascara",
    }
    assert {"CIB", "Edahabia"} <= set(tables["transactions"]["payment_instrument"].to_pylist())


@pytest.mark.parametrize(("table_name", "field", "bad_value", "error"), [
    ("transactions", "sender_account_id", "DZ-ACC-UNKNOWN", "transaction_account"),
    ("transactions", "timestamp", "before_window", "transaction_timestamp"),
    ("transactions", "amount_dzd", -1, "transaction_values"),
    ("transactions", "payment_channel", "Not a channel", "transaction_route"),
    ("transactions", "payment_instrument", "Wrong instrument", "transaction_instrument"),
    ("accounts", "institution_id", "DZ-BANK-UNKNOWN", "account_relationship"),
    ("accounts", "current_balance_dzd", 1, "account_balance_mismatch"),
    ("merchants", "supported_payment_channels", ["ATM"], "merchant_relationship"),
    ("customers", "customer_id", "duplicate", "customers_duplicate_ids"),
])
def test_validator_rejects_corruption(config, result, table_name, field, bad_value, error):
    tables, _ = result
    rows = tables[table_name].to_pylist()
    if bad_value == "before_window":
        bad_value = window(config)[0] - timedelta(seconds=1)
    if bad_value == "duplicate":
        bad_value = rows[1][field]
    rows[0][field] = bad_value
    changed = dict(tables)
    changed[table_name] = pa.Table.from_pylist(rows, schema=SCHEMAS[table_name])
    report = validate(changed, config)
    assert not report["valid"]
    assert report["errors"][error] > 0


def test_ledger_status_external_and_insufficient_funds():
    ledger = Ledger([{"account_id": "a", "opening_balance_dzd": 200},
                     {"account_id": "b", "opening_balance_dzd": 300}])
    for status in ("failed", "rejected"):
        ledger.post("a", "b", 400, status)
        ledger.post(None, "a", 500, status)
    assert ledger.balances == {"a": 200, "b": 300}
    assert ledger.external_net == 0
    ledger.post(None, "a", 100, "completed")
    ledger.post("a", "b", 170, "completed")
    ledger.post("b", None, 20, "completed")
    assert ledger.balances == {"a": 130, "b": 450}
    assert ledger.external_net == 80
    with pytest.raises(ValueError, match="available balance"):
        ledger.post("a", "b", 131, "completed")
    assert ledger.balances == {"a": 130, "b": 450}


def test_export_and_evaluation_isolation(tmp_path, config, result):
    tables, cases = result
    operational = tmp_path / "synthetic"
    for name, table in tables.items():
        write_parquet(table, operational / f"{name}.parquet")
    write_parquet(pa.Table.from_pylist(cases, schema=EVALUATION_SCHEMA),
                  tmp_path / "evaluation" / "cases.parquet")
    exported = read_tables(operational)
    assert set(p.name for p in operational.iterdir()) == {f"{name}.parquet" for name in SCHEMAS}
    assert validate(exported, config)["valid"]
    assert all(table.equals(exported[name], check_metadata=True) for name, table in tables.items())
    ids = set(exported["transactions"]["transaction_id"].to_pylist())
    assert {case["transaction_id"] for case in cases} <= ids
    assert Counter(case["scenario_kind"] for case in cases) == config.scenarios
    assert {case["case_id"] for case in cases}.isdisjoint(ids)
    for name, table in exported.items():
        assert table.schema.names == SCHEMAS[name].names
        serialized = json.dumps(table.to_pylist(), default=str, ensure_ascii=False)
        assert "scenario_kind" not in serialized and "expected_review" not in serialized and "DZ-EVAL-" not in serialized


def test_small_config_and_scenarios_disabled(config):
    c = DatasetConfig.model_validate(config.model_dump() | {
        "customers": 1, "accounts": 1, "banks": 1, "merchants": 1, "transactions": 20,
        "history_months": 1, "scenarios": {},
    })
    tables, cases = generate(c)
    assert validate(tables, c)["valid"]
    assert not cases
