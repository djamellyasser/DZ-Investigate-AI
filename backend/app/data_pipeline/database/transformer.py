import json

from app.models.investigation import ImportRun
from app.models.ledger import Account, Customer, Institution, Merchant, Transaction
from app.models.profiles import AccountProfile, CustomerComplaint, Document, FinancialProfile, FinancialProfileTransaction, KYCProfile

MODELS = (Institution, Customer, Account, Merchant, Transaction, KYCProfile, FinancialProfile,
          AccountProfile, Document, CustomerComplaint, FinancialProfileTransaction)
TABLES = {model.__table__.name: model.__table__
          for model in MODELS}
RECEIPT = ImportRun.__table__
REFS = {"source_transaction_ids": "period", "own_account_transfer_ids": "own_transfer",
        "recurrence_transaction_ids": "recurrence"}
RENAMES = {
    "customers": {"monthly_income_dzd": "monthly_income_centimes"},
    "accounts": {"opening_balance_dzd": "opening_balance_centimes", "current_balance_dzd": "current_balance_centimes"},
    "merchants": {"account_id": "settlement_account_id"},
    "transactions": {"amount_dzd": "amount_centimes"},
}


def transform(tables):
    rows = {name: [] for name in TABLES}
    for name, source in tables.items():
        renames = RENAMES.get(name, {})
        for raw in source.to_pylist():
            row = {renames.get(key, key): value for key, value in raw.items()}
            if name in {"customers", "accounts", "merchants"}:
                row["source"] = "synthetic:dz-banksim"
            if name == "documents" and row["structured_metadata"] is not None:
                row["structured_metadata"] = json.loads(row["structured_metadata"])
            if name == "financial_profiles":
                for field, kind in REFS.items():
                    rows["financial_profile_transactions"].extend(
                        dict(financial_profile_id=row["financial_profile_id"], reference_type=kind,
                             ordinal=i, transaction_id=tid)
                        for i, tid in enumerate(row.pop(field))
                    )
            rows[name].append(row)
    for name, table in TABLES.items():
        if any(set(row) != set(table.c.keys()) for row in rows[name]):
            raise ValueError(f"Unexpected transformed fields in {name}")
    return rows
