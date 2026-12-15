from app.data_pipeline.domain import supports_account
from app.data_pipeline.enrichment.provenance import ACCOUNT


def account_purpose(kind):
    return {
        "Savings account": "Épargne et réserve",
        "Business account": "Encaissements professionnels et règlements",
        "Postal current account": "Dépenses courantes et paiements postaux",
        "Current account": "Revenus et dépenses courantes",
    }[kind]


def authorized_channels(account, institution):
    return [c for c in institution["supported_payment_channels"] if supports_account(account["account_type"], c)]


def generate(inputs, as_of):
    rows = []
    for aid, account in inputs.accounts.items():
        customer = inputs.customers[account["customer_id"]]
        purpose = account_purpose(account["account_type"])
        rows.append(dict(
            account_id=aid, customer_id=customer["customer_id"], institution_id=account["institution_id"],
            account_purpose=purpose, account_opening_reason="Gestion des flux déclarés",
            expected_usage=purpose, authorized_payment_channels=authorized_channels(
                account, inputs.institutions[account["institution_id"]],
            ),
            expected_monthly_activity="limited" if account["account_type"] == "Savings account" else "regular",
            last_profile_review_date=max(account["opening_date"], min(as_of, as_of.replace(day=1))),
            account_metadata_status="active", source=ACCOUNT,
        ))
    return rows
