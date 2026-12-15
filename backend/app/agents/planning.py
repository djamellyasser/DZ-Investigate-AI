"""Operational rule profiles and evidence-backed checklist projection."""

CORE = ("get_alert", "calculate_statistics", "verify_evidence")
PROFILES = {
    "R01": ("Unusual transaction activity", ("customer", "transaction", "compliance"),
            ("get_customer_profile", "get_kyc_documents", "search_regulations")),
    "R02": ("Unusual transaction activity", ("transaction",), ("compare_activity",)),
    "R03": ("KYC inconsistencies", ("customer", "transaction"), ("get_customer_profile", "get_kyc_documents")),
    "R04": ("Related-account investigation", ("transaction",), ("build_transaction_graph",)),
    "R05": ("Money laundering alert", ("transaction", "compliance"), ("build_transaction_graph", "search_regulations")),
    "R06": ("Payment fraud", ("transaction",), ("get_transactions", "compare_activity")),
    "R07": ("Payment fraud", ("transaction",), ("compare_activity",)),
    "R08": ("KYC inconsistencies", ("customer", "transaction"), ("get_customer_profile", "get_kyc_documents")),
    "R09": ("Customer dispute", ("customer", "transaction", "compliance"),
            ("get_customer_complaints", "search_regulations")),
    "R10": ("Unusual business activity", ("customer", "transaction", "compliance"),
            ("get_customer_profile", "get_kyc_documents", "compare_activity", "search_regulations")),
}
OBJECTIVES = {
    "get_alert": "Retrieve the alert and its recorded trigger.",
    "get_customer_profile": "Retrieve the customer profile available at the cutoff.",
    "get_kyc_documents": "Locate supporting documentation and record documentation gaps.",
    "get_customer_complaints": "Retrieve documented disputes within the investigation scope.",
    "calculate_statistics": "Recompute transaction activity from scoped records.",
    "get_transactions": "Retrieve the movements relevant to the alert window.",
    "compare_activity": "Compare observation and baseline transaction activity.",
    "build_transaction_graph": "Inspect the scoped account relationships.",
    "search_regulations": "Retrieve available regulatory passages for qualified review.",
    "verify_evidence": "Independently verify at least one factual claim against its source.",
}


def profile(rule):
    return PROFILES.get(rule, ("General investigation", ("customer", "transaction", "compliance"),
                               ("get_customer_profile", "get_kyc_documents", "search_regulations")))


def checklist(rule, observations, *, active):
    category, _, required = profile(rule)
    latest = {}
    verified = None
    for item in observations:
        data = item["payload"]
        latest[data["tool"]] = item
        if data.get("verification_status") == "verified" and data["tool"] == "verify_evidence":
            verified = item
    checks = []
    for tool in (*CORE, *required):
        item = (verified or latest.get(tool)) if tool == "verify_evidence" else latest.get(tool)
        data = item["payload"] if item else {}
        counts = (data.get("result") or {}).get("counts", {})
        success = data.get("status") == "success"
        if tool == "get_kyc_documents":
            success = success and bool(counts.get("documents")) and not data["result"].get("missing_documents")
        if tool == "verify_evidence":
            success = verified is not None
        if tool == "search_regulations":
            success = success and bool(counts.get("passages"))
        if success:
            status = "COMPLETED"
        elif item and item["kind"] == "tool.started":
            status = "IN_PROGRESS" if active else "BLOCKED"
        elif data.get("status") in {"success", "partial", "no_data", "insufficient_data"}:
            status = "BLOCKED"
        else:
            status = "FAILED" if item else "PENDING"
        checks.append({"check_id": tool, "description": OBJECTIVES[tool], "status": status,
                       "required": True, "result_reference": item["seq"] if item else None,
                       "source_references": (data.get("result") or {}).get("references", []),
                       "completion_reason": data.get("error") or data.get("status"),
                       "completed_at": item["created_at"] if success else None})
    done = sum(check["status"] == "COMPLETED" for check in checks)
    return {"investigation_type": category, "checks": checks, "completed": done,
            "total": len(checks), "percentage": round(100 * done / len(checks), 2) if checks else None}
