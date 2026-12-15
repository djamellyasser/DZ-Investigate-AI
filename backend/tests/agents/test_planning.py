from app.agents.planning import checklist, profile


def event(tool, status, seq=1, **extra):
    return {"kind": "tool.finished", "seq": seq, "created_at": "2025-01-01T00:00:00Z",
            "payload": {"tool": tool, "status": status, **extra}}


def test_dispute_and_related_account_have_different_required_checks():
    assert profile("R09")[1] != profile("R04")[1]
    assert "get_customer_complaints" in profile("R09")[2]
    assert "build_transaction_graph" in profile("R04")[2]


def test_completeness_depends_on_tool_outcomes_not_agent_progress():
    result = checklist("R01", [
        event("calculate_statistics", "success"),
        event("verify_evidence", "success", verification_status="contradicted"),
        event("get_kyc_documents", "success", result={"counts": {"documents": 1}, "missing_documents": True}),
        event("search_regulations", "error", error="provider_unavailable"),
    ], active=False)
    by_tool = {check["check_id"]: check for check in result["checks"]}
    assert by_tool["verify_evidence"]["status"] == "BLOCKED"
    assert by_tool["get_kyc_documents"]["status"] == "BLOCKED"
    assert by_tool["search_regulations"]["status"] == "FAILED"
    assert result["completed"] == 1
    assert result["percentage"] == round(100 / result["total"], 2)
