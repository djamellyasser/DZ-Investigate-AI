from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.data_pipeline.enrichment.complaint_generator import view_at as complaint_view
from app.data_pipeline.enrichment.document_generator import view_at as document_view
from app.data_pipeline.enrichment.kyc_generator import view_at as kyc_view
from app.repositories.banking import BankingRepository

ZONE = ZoneInfo("Africa/Algiers")


def matches(actual, expected, keys, label):
    if expected is None or actual is None:
        if expected is actual:
            return
        raise ValueError(f"Historical availability mismatch: {label}")
    for key in keys:
        value = expected[key]
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        if actual[key] != value:
            raise ValueError(f"Historical field mismatch: {label}.{key}")


def verify_asof(connection, release, report):
    repo = BankingRepository(connection)
    rows = release.rows
    checks = {"transaction_cutoff": 0, "document_cutoff": 0, "kyc_cutoff": 0, "complaint_cutoff": 0, "snapshot_cutoff": 0}

    def at(day):
        return datetime.combine(day, time.max, ZONE)

    for row in rows["transactions"][:15]:
        account = row["sender_account_id"] or row["receiver_account_id"]
        stamp = row["timestamp"]
        start = stamp - timedelta(seconds=1)
        prior = repo.transactions(account, start_at=start, as_of=stamp - timedelta(microseconds=1))
        visible = repo.transactions(account, start_at=start, as_of=stamp)
        if any(t["transaction_id"] == row["transaction_id"] for t in prior) or not any(
            t["transaction_id"] == row["transaction_id"] for t in visible
        ):
            raise ValueError("Transaction cutoff failed")
        checks["transaction_cutoff"] += 2

    for row in [r for r in rows["documents"] if r["verification_date"] and r["submission_date"] < r["verification_date"]][:15]:
        for day in (row["submission_date"] - timedelta(days=1), row["submission_date"], row["verification_date"]):
            projected = document_view(row, day) if row["submission_date"] <= day else None
            actual = next((d for d in repo.documents(row["customer_id"], as_of=at(day))
                           if d["document_id"] == row["document_id"]), None)
            matches(actual, projected, ("document_status", "verification_status", "verification_source",
                  "verification_date", "verification_requested_date", "content_hash"), "document")
            checks["document_cutoff"] += 1

    for row in [r for r in rows["kyc_profiles"] if r["valid_until"]][:15]:
        versions = [r for r in rows["kyc_profiles"] if r["customer_id"] == row["customer_id"]]
        for day in (row["valid_until"] - timedelta(days=1), row["valid_until"], row["valid_until"] + timedelta(days=20)):
            matches(repo.kyc(row["customer_id"], as_of=at(day)), kyc_view(versions, day),
                    ("kyc_id", "verification_status", "last_review_date", "next_review_date",
                     "verification_date", "verification_source", "valid_until", "is_current"), "kyc")
            checks["kyc_cutoff"] += 1

    for row in [r for r in rows["customer_complaints"] if r["resolution_date"]][:15]:
        for day in (row["submission_date"] - timedelta(days=1), row["submission_date"], row["resolution_date"]):
            actual = next((r for r in repo.complaints(row["customer_id"], as_of=at(day))
                           if r["complaint_id"] == row["complaint_id"]), None)
            matches(actual, complaint_view(row, day),
                    ("complaint_status", "resolution_date", "resolution_summary"), "complaint")
            checks["complaint_cutoff"] += 1

    for row in rows["financial_profiles"][:15]:
        for day, expected in ((row["profile_period_end"], False), (row["available_from"], True)):
            profiles = repo.financial_profiles(row["customer_id"], as_of=at(day))
            if any(p["financial_profile_id"] == row["financial_profile_id"] for p in profiles) != expected:
                raise ValueError("Financial snapshot cutoff failed")
            checks["snapshot_cutoff"] += 1
    report["historical_assertions"] = checks
