from collections import defaultdict
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
from pathlib import Path

from app.data_pipeline.exporter import SCHEMAS as PHASE1_SCHEMAS

DECLARATION = "synthetic:customer_declaration"
DOCUMENT = "synthetic:supporting_document"
VERIFICATION = "synthetic:verification_simulation"
ACCOUNT = "synthetic:account_metadata"
COMPLAINT = "synthetic:customer_complaint"
CALCULATED = "calculated:dz-banksim/phase-1"
WATERMARK = "DOCUMENT FICTIF — DONNÉES SYNTHÉTIQUES — NON VALABLE"


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def protected_hashes(directory: Path, original_cases: Path):
    hashes = {f"operational/{name}.parquet": file_hash(directory / f"{name}.parquet") for name in PHASE1_SCHEMAS}
    hashes["evaluation/investigation_cases.parquet"] = file_hash(original_cases)
    return hashes


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(text, metadata):
    return sha256(canonical_json([text, metadata]).encode("utf-8")).hexdigest()


def index(rows, key):
    return {row[key]: row for row in rows}


@dataclass
class Inputs:
    customers: dict
    accounts: dict
    institutions: dict
    merchants: dict
    transactions: dict
    accounts_by_customer: dict
    transactions_by_customer: dict

    @classmethod
    def from_tables(cls, tables):
        keys = {"customers": "customer_id", "accounts": "account_id", "institutions": "institution_id",
                "merchants": "merchant_id", "transactions": "transaction_id"}
        rows = {name: index(tables[name].to_pylist(), key) for name, key in keys.items()}
        accounts_by_customer = defaultdict(list)
        for account in rows["accounts"].values():
            accounts_by_customer[account["customer_id"]].append(account)
        involved = defaultdict(list)
        owners = {aid: row["customer_id"] for aid, row in rows["accounts"].items()}
        for tx in rows["transactions"].values():
            customer_ids = {owners[aid] for aid in (tx["sender_account_id"], tx["receiver_account_id"]) if aid}
            for cid in sorted(customer_ids):
                involved[cid].append(tx)
        return cls(**rows, accounts_by_customer=accounts_by_customer, transactions_by_customer=involved)
