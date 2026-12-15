from datetime import timedelta

from app.data_pipeline.enrichment.provenance import COMPLAINT

CATEGORIES = (
    "Failed electronic payment", "Disputed transaction", "Duplicate payment complaint",
    "Delayed bank transfer", "Incorrect merchant charge", "Unrecognized transaction",
    "ATM withdrawal issue", "Payment service unavailability",
)


def generate(inputs, config, rng, start):
    as_of = config.as_of_date
    all_tx = [tx for tx in inputs.transactions.values() if tx["timestamp"].date() <= as_of]
    candidates = {
        "Failed electronic payment": [tx for tx in all_tx if tx["transaction_status"] == "failed"
                                      and tx["payment_channel"] in {"TPE", "Internet", "Mobile", "QR"}],
        "Disputed transaction": [tx for tx in all_tx if tx["sender_account_id"] and tx["transaction_status"] == "completed"],
        "Duplicate payment complaint": [tx for tx in all_tx if tx["merchant_id"] and tx["transaction_status"] == "completed"],
        "Delayed bank transfer": [tx for tx in all_tx if tx["transaction_type"] == "Bank transfer"],
        "Incorrect merchant charge": [tx for tx in all_tx if tx["merchant_id"]],
        "Unrecognized transaction": [tx for tx in all_tx if tx["sender_account_id"] and tx["transaction_status"] == "completed"],
        "ATM withdrawal issue": [tx for tx in all_tx if tx["payment_channel"] == "ATM"],
    }
    accounts = list(inputs.accounts.values())
    rows = []
    for i in range(config.complaints.target_records):
        kind = CATEGORIES[i % len(CATEGORIES)] if i < len(CATEGORIES) else rng.choice(CATEGORIES)
        pool = candidates.get(kind, [])
        tx = rng.choice(pool) if pool else None
        account = (inputs.accounts[tx["sender_account_id"] or tx["receiver_account_id"]] if tx else rng.choice(accounts))
        earliest = max(start, account["opening_date"], tx["timestamp"].date() if tx else start)
        submitted = earliest + timedelta(days=rng.randint(0, min(18, (as_of - earliest).days)))
        resolved = submitted + timedelta(days=rng.randint(2, 21))
        resolution = resolved if rng.random() < 0.65 and resolved <= as_of else None
        rows.append(dict(
            complaint_id=f"DZ-CMP-{i + 1:06d}", customer_id=account["customer_id"], account_id=account["account_id"],
            transaction_id=tx["transaction_id"] if tx else None, complaint_type=kind,
            submission_date=submitted, complaint_description=f"Signalement client simulé : {kind}. Vérification demandée.",
            complaint_channel=rng.choice(("Agency", "Telephone", "Secure messaging", "Mobile")),
            complaint_status="resolved" if resolution else "open", resolution_date=resolution,
            resolution_summary="Examen de la demande et réponse au client." if resolution else None,
            source=COMPLAINT,
        ))
    return rows


def status_at(complaint, day):
    if complaint["submission_date"] > day:
        return None
    if complaint["resolution_date"] is not None and complaint["resolution_date"] <= day:
        return "resolved"
    return "open"


def view_at(complaint, day):
    state = status_at(complaint, day)
    if state is None:
        return None
    projected = complaint | {"complaint_status": state}
    if state == "open":
        projected.update(resolution_date=None, resolution_summary=None)
    return projected
