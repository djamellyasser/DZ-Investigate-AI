from collections import Counter, defaultdict
from datetime import timedelta
import json
from pathlib import Path
import re

from pypdf import PdfReader

from app.data_pipeline.behavior_engine import window
from app.data_pipeline.enrichment import financial_profiles
from app.data_pipeline.enrichment.account_profiles import authorized_channels
from app.data_pipeline.enrichment.complaint_generator import status_at as complaint_at
from app.data_pipeline.enrichment.config import KYC_STATES
from app.data_pipeline.enrichment.document_generator import TITLES, status_at as document_at
from app.data_pipeline.enrichment.kyc_generator import verification_at
from app.data_pipeline.enrichment.provenance import WATERMARK, content_hash, file_hash, index

SENSITIVE = re.compile(r"(?<![\w-])\d{13,24}(?![\w-])")


def validate(inputs, config, phase1_config, data, original, cases, pdf_dir: Path):
    errors = Counter()

    def check(condition, key):
        if not condition:
            errors[key] += 1

    ids = {"kyc_profiles": "kyc_id", "financial_profiles": "financial_profile_id",
           "account_profiles": "account_id", "documents": "document_id", "customer_complaints": "complaint_id"}
    for name, key in ids.items():
        check(len(data[name]) == len({row[key] for row in data[name]}), f"{name}_identifiers")
        check(all(row["customer_id"] in inputs.customers for row in data[name]), f"{name}_customer")
    if errors:
        return {"valid": False, "errors": dict(errors)}

    as_of = config.as_of_date
    by_customer = defaultdict(list)
    for kyc in data["kyc_profiles"]:
        by_customer[kyc["customer_id"]].append(kyc)
        check(kyc["synthetic"] and kyc["verification_status"] in KYC_STATES, "kyc_values")
        funds = inputs.customers[kyc["customer_id"]]["monthly_income_dzd"]
        check(kyc["declared_monthly_income_centimes"] == funds and
              kyc["declared_annual_income_centimes"] == funds * 12, "kyc_amount")
        check(kyc["valid_from"] <= kyc["recorded_date"] <= kyc["last_review_date"] <= as_of
              and kyc["next_review_date"] >= kyc["last_review_date"], "kyc_dates")
        if kyc["verification_date"]:
            check(kyc["valid_from"] <= kyc["verification_date"] <= kyc["last_review_date"], "kyc_verification_date")
        if kyc["valid_until"]:
            check(kyc["last_review_date"] < kyc["valid_until"], "kyc_historical_cutoff")
        if kyc["is_current"]:
            check(verification_at(kyc, as_of) == kyc["verification_status"], "kyc_current_status")
    for cid in inputs.customers:
        versions = sorted(by_customer[cid], key=lambda p: p["valid_from"])
        check(bool(versions) and versions[-1]["valid_until"] is None and
              sum(p["is_current"] for p in versions) == 1 and versions[-1]["is_current"], "kyc_coverage")
        for left, right in zip(versions, versions[1:]):
            check(left["valid_until"] == right["valid_from"] > left["valid_from"], "kyc_intervals")

    accounts = index(data["account_profiles"], "account_id")
    check(set(accounts) == set(inputs.accounts), "account_coverage")
    for aid, row in accounts.items():
        account = inputs.accounts.get(aid)
        check(account is not None and (row["customer_id"], row["institution_id"]) ==
              (account["customer_id"], account["institution_id"]), "account_ownership")
        if account:
            check(row["authorized_payment_channels"] == authorized_channels(
                account, inputs.institutions[account["institution_id"]]), "account_channels")
            check(account["opening_date"] <= row["last_profile_review_date"] <= as_of, "account_review_date")

    check(len(data["documents"]) == config.documents.target_records, "document_count")
    pdf_count = 0
    for row in data["documents"]:
        aid, tid, day = row["account_id"], row["transaction_id"], row["submission_date"]
        account = inputs.accounts.get(aid)
        tx = inputs.transactions.get(tid)
        check(row["synthetic"] and row["document_type"] in TITLES, "document_values")
        check(aid is None or (account is not None and account["customer_id"] == row["customer_id"]), "document_ownership")
        check(tid is None or (tx is not None and aid is not None and
              aid in (tx["sender_account_id"], tx["receiver_account_id"])), "document_transaction")
        check(row["requested_date"] <= as_of and row["document_status"] == document_at(row, as_of), "document_status")
        if day is None:
            check(all(row[k] is None for k in ("content_hash", "structured_metadata", "issue_date", "extracted_text",
                                               "file_path", "verification_date")), "missing_document_content")
            continue
        check(row["issue_date"] is not None and row["issue_date"] <= day <= as_of and
              row["requested_date"] <= day and (not tx or tx["timestamp"].date() <= row["issue_date"])
              and (not account or account["opening_date"] <= row["issue_date"]), "document_dates")
        if row["expiration_date"]:
            check(row["issue_date"] is not None and row["issue_date"] <= row["expiration_date"], "document_expiration")
        if row["verification_date"]:
            check(row["verification_requested_date"] is not None and
                  day <= row["verification_requested_date"] <= row["verification_date"] <= as_of, "document_verification")
        try:
            meta = json.loads(row["structured_metadata"])
            check(meta["template"] == row["document_type"] and meta["document_reference"] == row["document_id"]
                  and meta["currency"] == "DZD" and (tx is None or meta["amount_centimes"] == tx["amount_dzd"]),
                  "document_metadata")
        except (TypeError, ValueError, KeyError):
            errors["document_metadata"] += 1
        check(row["content_hash"] == content_hash(row["extracted_text"], row["structured_metadata"]), "document_content_hash")
        check(not SENSITIVE.search(row["extracted_text"] or ""), "sensitive_identifier")
        if row["file_path"] is None:
            check(row["file_sha256"] is None, "document_pdf_metadata")
            continue
        if row["file_path"] != f"documents/{row['document_id']}.pdf":
            errors["document_pdf_path"] += 1
            continue
        file = pdf_dir / row["file_path"]
        pdf_count += 1
        check(file.is_file(), "document_pdf_missing")
        if file.is_file():
            check(file_hash(file) == row["file_sha256"], "document_pdf_hash")
            texts = [page.extract_text() for page in PdfReader(file).pages]
            check(bool(texts) and all(WATERMARK in text and not SENSITIVE.search(text) for text in texts), "document_pdf_watermark")
    available = sum(r["submission_date"] is not None for r in data["documents"])
    expected_pdfs = min(config.documents.pdf_sample_count, available) if config.documents.generate_pdf_samples else 0
    check(pdf_count == expected_pdfs, "pdf_count")

    check(len(data["customer_complaints"]) == config.complaints.target_records, "complaint_count")
    for complaint in data["customer_complaints"]:
        aid, tid = complaint["account_id"], complaint["transaction_id"]
        account, tx = inputs.accounts.get(aid), inputs.transactions.get(tid)
        day, end = complaint["submission_date"], complaint["resolution_date"]
        check(account is not None and account["customer_id"] == complaint["customer_id"], "complaint_account")
        check(tid is None or (tx is not None and aid in (tx["sender_account_id"], tx["receiver_account_id"])), "complaint_transaction")
        check(day <= as_of and (not tx or tx["timestamp"].date() <= day) and
              (not account or account["opening_date"] <= day) and (end is None or day <= end <= as_of)
              and complaint["complaint_status"] == complaint_at(complaint, as_of), "complaint_dates")
        check(not SENSITIVE.search(complaint["complaint_description"]), "sensitive_identifier")

    start, end = window(phase1_config)
    recalculated = financial_profiles.generate(
        inputs, config, data["kyc_profiles"], start.date(), end.date() - timedelta(days=1),
    )
    check(recalculated == data["financial_profiles"], "financial_reconciliation")
    evaluate_cases(inputs, config, data, original, cases, check)
    return {"valid": not errors, "errors": dict(errors), "row_counts": {name: len(rows) for name, rows in data.items()},
            "pdf_count": pdf_count, "evaluation_cases": len(cases)}


def evaluate_cases(inputs, config, data, original, cases, check):
    originals = index(original, "case_id")
    check([c["case_id"] for c in cases] == ([c["case_id"] for c in original] if config.evaluation.enrich_existing_cases else []),
          "evaluation_preservation")
    by_type = {
        "document": index(data["documents"], "document_id"),
        "complaint": index(data["customer_complaints"], "complaint_id"),
        "financial": index(data["financial_profiles"], "financial_profile_id"),
        "kyc": index(data["kyc_profiles"], "kyc_id"),
    }
    for case in cases:
        source = originals.get(case["case_id"])
        stamp, cid = case["investigation_timestamp"], case["customer_id"]
        day = stamp.date()
        check(source is not None and case["original_transaction_id"] == source["transaction_id"] and
              case["original_scenario_kind"] == source["scenario_kind"] and
              case["original_reported_amount_centimes"] == source["reported_amount_minor"], "evaluation_anchor")
        check(day <= config.as_of_date, "evaluation_date")
        own = {a["account_id"] for a in inputs.accounts_by_customer[cid]}
        check(set(case["relevant_account_ids"]) <= own, "evaluation_accounts")
        for tid in case["relevant_transaction_ids"]:
            tx = inputs.transactions.get(tid)
            check(tx is not None and tx["timestamp"] <= stamp and
                  any(tx[k] in own for k in ("sender_account_id", "receiver_account_id")), "evaluation_transaction")
        for key in case["relevant_document_ids"]:
            row = by_type["document"].get(key)
            check(row is not None and row["customer_id"] == cid and
                  document_at(row, day) not in (None, "missing"), "evaluation_document_asof")
        for key in case["relevant_complaint_ids"]:
            row = by_type["complaint"].get(key)
            check(row is not None and row["customer_id"] == cid and
                  complaint_at(row, day) is not None, "evaluation_complaint_asof")
        supplemental = index(case["supplemental_evidence"], "evidence_id")
        anchor = inputs.transactions.get(case["original_transaction_id"])
        check(all(anchor and anchor["timestamp"].date() <= item["submitted_date"] <= day
                  and item["amount_centimes"] == case["original_reported_amount_centimes"]
                  for item in supplemental.values()),
              "evaluation_supporting_evidence")
        for reference in case["expected_evidence_references"]:
            kind, key = reference.split(":", 1)
            if kind == "supplemental":
                check(key in supplemental, "evaluation_supplemental_reference")
                continue
            if kind in {"phase1-evaluation", "transaction"}:
                check(key == case["case_id"] if kind == "phase1-evaluation" else key in case["relevant_transaction_ids"], "evaluation_reference")
                continue
            row = by_type.get(kind, {}).get(key)
            check(row is not None and row["customer_id"] == cid, "evaluation_reference")
            if row is None:
                continue
            if kind == "document":
                check(document_at(row, day) not in (None, "missing"), "evaluation_document_asof")
            elif kind == "complaint":
                check(complaint_at(row, day) is not None, "evaluation_complaint_asof")
            elif kind == "financial":
                check(row["available_from"] <= day, "evaluation_financial_asof")
            else:
                check(row["recorded_date"] <= day and (row["valid_until"] is None or day < row["valid_until"]), "evaluation_kyc_asof")
