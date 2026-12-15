"""Bounded, allowlisted trace views for authenticated investigation workspaces."""
from contextvars import ContextVar
from uuid import uuid4

execution = ContextVar("agent_execution", default={})
ARGUMENTS = {
    "account_id", "root_account_id", "customer_id", "alert_id", "start_date", "end_date", "max_nodes",
    "max_edges", "max_hops", "page_size", "limit", "direction", "status", "transaction_status",
    "claim_type", "field", "top_k", "language", "query", "observation_start", "observation_end",
    "baseline_start", "baseline_end", "grouping",
}
FIGURES = {
    "attempts", "completed", "failed", "rejected", "external_inflow_centimes", "external_outflow_centimes",
    "median_centimes", "unique_counterparties",
}
COLLECTIONS = ("transactions", "documents", "complaints", "passages", "profiles", "relationships", "rule_hits", "nodes", "edges")


def start(agent, round_number):
    return execution.set({"agent": agent, "execution_id": uuid4().hex, "round": round_number})


def arguments(values):
    return {key: value[:280] if isinstance(value, str) else value for key, value in values.items()
            if key in ARGUMENTS and isinstance(value, (str, int, bool))}


def references(items):
    return [{key: item[key] for key in ("source_type", "record_id", "source_system") if key in item}
            for item in items[:15]]


def tool_result(result):
    data = result.get("data") or {}
    counts = {key: len(data[key]) for key in COLLECTIONS if isinstance(data.get(key), list)}
    values = {key: value for key, value in (data.get("figures") or {}).items() if key in FIGURES}
    return {
        "counts": counts, "figures": values,
        "missing_documents": bool(data.get("missing_documents")),
        "verification_status": data.get("verification_status"),
        "references": references(result.get("source_references", [])),
        "limitations": result.get("limitations", [])[:3],
    }


def node_result(result):
    if "draft" in result:
        draft = result["draft"]
        return {"facts": draft["facts"], "missing": draft["missing_information"],
                "limitations": draft["uncertainties"], "alternatives": draft["alternatives_to_test"]}
    if "verified" in result:
        return result["verified"] | {"assessment": result["assessment"], "alternatives": result["assessment"]["alternatives"]}
    if "findings" in result:
        view = result["findings"][0]
        return view | ({"branches": result["branches"]} if "branches" in result else {})
    return {"branches": result.get("branches", [])}
