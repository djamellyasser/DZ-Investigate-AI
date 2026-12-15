import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import pyarrow as pa
import pyarrow.parquet as pq

from app.data_pipeline.domain import LOCAL_ZONE

S = pa.string()
I = pa.int64()
D = pa.date32()
L = pa.list_(pa.field("element", S, nullable=False))
T = pa.timestamp("us", tz=LOCAL_ZONE)


def fields(**columns):
    return pa.schema([pa.field(name, dtype, nullable=name in {
        "sender_account_id", "receiver_account_id", "merchant_id", "reported_amount_minor",
    }) for name, dtype in columns.items()])


SCHEMAS = {
    "institutions": fields(institution_id=S, institution_name=S, institution_type=S, country=S,
                           supported_payment_channels=L, source=S),
    "customers": fields(customer_id=S, first_name=S, last_name=S, age=I, wilaya=S, municipality=S,
                        occupation=S, employment_status=S, customer_type=S, monthly_income_dzd=I,
                        income_source=S, registration_date=D),
    "accounts": fields(account_id=S, customer_id=S, institution_id=S, account_type=S, opening_date=D,
                       opening_balance_dzd=I, current_balance_dzd=I, currency=S, account_status=S),
    "merchants": fields(merchant_id=S, merchant_name=S, merchant_category=S, wilaya=S, account_id=S,
                        supported_payment_channels=L).set(0, pa.field("merchant_id", S, nullable=False)),
    "transactions": fields(transaction_id=S, timestamp=T, sender_account_id=S, receiver_account_id=S,
                           amount_dzd=I, currency=S, transaction_type=S, payment_channel=S,
                           payment_instrument=S, merchant_id=S, transaction_status=S, description=S, source=S),
}
EVALUATION_SCHEMA = fields(case_id=S, scenario_kind=S, transaction_id=S, ledger_amount_minor=I,
                           reported_amount_minor=I, monthly_income_minor=I, evidence=S, expected_review=S)


def operational_tables(rows):
    if set(rows) != set(SCHEMAS):
        raise ValueError("Unexpected operational table names")
    tables = {}
    for name, schema in SCHEMAS.items():
        if any(set(row) != set(schema.names) for row in rows[name]):
            raise ValueError(f"Unexpected fields in {name}")
        table = pa.Table.from_pylist(rows[name], schema=schema)
        tables[name] = table.replace_schema_metadata({
            b"dataset": b"DZ-BankSim",
            b"synthetic": b"true",
            b"money": b"integer centimes of Algerian dinar (1 DZD = 100 centimes)",
        })
    return tables


def write_parquet(table, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
    try:
        pq.write_table(table, temp, compression="zstd")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(value, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read_tables(directory: Path):
    return {name: pq.read_table(directory / f"{name}.parquet") for name in SCHEMAS}
