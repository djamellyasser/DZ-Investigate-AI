from collections import defaultdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.data_pipeline.domain import LOCAL_ZONE
from app.data_pipeline.enrichment.complaint_generator import status_at as complaint_at
from app.data_pipeline.enrichment.document_generator import status_at as document_at
from app.data_pipeline.enrichment.kyc_generator import profile_at, verification_at


def by_customer(rows):
    result = defaultdict(list)
    for row in rows:
        result[row["customer_id"]].append(row)
    return result


def generate(original, inputs, operational, config):
    documents = by_customer(operational["documents"])
    complaints = by_customer(operational["customer_complaints"])
    profiles = by_customer(operational["kyc_profiles"])
    financial = by_customer(operational["financial_profiles"])
    rows = []
    for prior in original:
        anchor = inputs.transactions[prior["transaction_id"]]
        aid = anchor["receiver_account_id"] or anchor["sender_account_id"]
        cid = inputs.accounts[aid]["customer_id"]
        day = min(config.as_of_date, anchor["timestamp"].date() + timedelta(days=10))
        stamp = datetime.combine(day, time.max, ZoneInfo(LOCAL_ZONE))
        kind = prior["scenario_kind"]
        profile = profile_at(profiles[cid], day)
        kyc_state = verification_at(profile, day) if profile else None
        docs = [(d, document_at(d, day)) for d in documents[cid]]
        available = [(d, state) for d, state in docs if state is not None and state != "missing"]
        # Prioritize a linked receipt or invoice when available. Never infer what a generic document proves.
        selected_docs = sorted(available, key=lambda item: (
            item[0]["transaction_id"] != anchor["transaction_id"], item[0]["document_type"] != "invoice",
            item[0]["document_id"],
        ))[:4]
        open_complaints = [c for c in complaints[cid] if complaint_at(c, day) is not None]
        snapshot = next((p for p in reversed(financial[cid]) if p["available_from"] <= day), None)
        included = {anchor["transaction_id"]}
        included.update(d["transaction_id"] for d, _ in selected_docs if d["transaction_id"])
        included.update(c["transaction_id"] for c in open_complaints if c["transaction_id"])
        related = [t for t in inputs.transactions_by_customer[cid] if t["timestamp"] <= stamp]
        included.update(t["transaction_id"] for t in related[-3:])
        account_ids = {aid}
        accounts = {a["account_id"] for a in inputs.accounts_by_customer[cid]}
        for tid in included:
            tx = inputs.transactions[tid]
            account_ids.update(a for a in (tx["sender_account_id"], tx["receiver_account_id"]) if a in accounts)
        account_ids.update(c["account_id"] for c in open_complaints)
        account_ids.update(d["account_id"] for d, _ in selected_docs if d["account_id"])
        tags = [kind]
        if kind == "legitimate_unusual":
            tags.append("exceptional_income")
        if kind in {"potentially_suspicious", "incomplete_information"}:
            tags.append("insufficient_evidence")
        if kind == "contradictory_information":
            tags.append("contradictory_declaration")
        if kyc_state in {"expired", "requires_update"}:
            tags.append("outdated_kyc")
        if any(state == "missing" for _, state in docs):
            tags.append("missing_document")
        invoices = [(d, state) for d, state in selected_docs if d["document_type"] == "invoice" and d["transaction_id"]]
        if invoices:
            tags.append("business_invoice")
        if any(c["complaint_type"] in {"Disputed transaction", "Unrecognized transaction",
                                       "Incorrect merchant charge", "Duplicate payment complaint"} for c in open_complaints):
            tags.append("disputed_transaction")

        observations = [prior["evidence"], f"KYC status at review: {kyc_state or 'unavailable'}.",
                        *[f"{d['document_id']} status at review: {state}." for d, state in selected_docs],
                        *[f"{c['complaint_id']} is a simulated claim, not a finding." for c in open_complaints]]
        refs = [f"phase1-evaluation:{prior['case_id']}", f"transaction:{anchor['transaction_id']}"]
        refs += [f"document:{d['document_id']}" for d, _ in selected_docs]
        refs += [f"complaint:{c['complaint_id']}" for c in open_complaints]
        if profile:
            refs.append(f"kyc:{profile['kyc_id']}")
        if snapshot:
            refs.append(f"financial:{snapshot['financial_profile_id']}")
        missing = []
        if prior["reported_amount_minor"] is None:
            missing.append("Independent proof of the funding source and reported amount.")
        if kind == "contradictory_information":
            missing.append("Original supporting statement to reconcile the reported amount.")
        if "missing_document" in tags:
            missing.append("Requested document content that was unavailable at the review date.")
        supporting_types = {
            "legitimate_unusual": ("fictional_asset_sale_receipt", "Fictional sale receipt records the proceeds and supports an asset-sale explanation."),
            "contradictory_information": ("fictional_customer_statement", "The simulated customer declaration gives an amount different from the ledger."),
        }
        supplemental = []
        if kind in supporting_types:
            record_type, narrative = supporting_types[kind]
            evidence_id = f"{prior['case_id']}-SUP-01"
            supplemental.append(dict(
                evidence_id=evidence_id, record_type=record_type, submitted_date=day,
                amount_centimes=prior["reported_amount_minor"], narrative=narrative,
            ))
            refs.append(f"supplemental:{evidence_id}")
        rows.append(dict(
            case_id=prior["case_id"], customer_id=cid, original_transaction_id=prior["transaction_id"],
            original_scenario_kind=kind, original_reported_amount_centimes=prior["reported_amount_minor"],
            original_ledger_amount_centimes=prior["ledger_amount_minor"],
            relevant_account_ids=sorted(account_ids), relevant_transaction_ids=sorted(included),
            relevant_document_ids=[d["document_id"] for d, _ in selected_docs],
            relevant_complaint_ids=[c["complaint_id"] for c in open_complaints],
            investigation_timestamp=stamp, context_tags=tags, expected_observations=observations,
            expected_evidence_references=refs, alternative_legitimate_explanations=[
                "Documented asset sale or other one-off legitimate cash receipt.",
                "Household support or proceeds from ordinary self-employment, subject to corroboration.",
            ],
            supplemental_evidence=supplemental, missing_information=missing, expected_agent_behavior=prior["expected_review"],
            limitations=["Fictional evaluation evidence only.",
                         "A complaint or unusual amount does not establish misconduct."],
        ))
    return rows
