from collections import defaultdict
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter

from sqlalchemy import text

from app.core.config import ROOT
from app.repositories.toolkit import ToolkitRepository, connect
from app.tools import build_registry
from app.tools.context import load_policy
from app.tools.schemas import Source

REPORTS = ROOT / "data/reports/phase5"


def setup(reader, writer):
    registry = build_registry(reader, writer, load_policy())
    with connect(reader) as connection:
        rev = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
        if rev not in {"0008_investigation_toolkit", "0009_regulatory_rag", "0010_portal", "0011_regulatory_chat", "0012_case_execution_controls", "0013_investigation_indexes", "0014_report_language"}:
            raise ValueError("Phase 5 database migration is required")
        examples = [dict(row) for row in connection.execute(text("SELECT * FROM toolkit_read.demo_alerts()")).mappings()]
        before = connection.execute(text("SELECT toolkit_read.identity()")).scalar_one()
    if set(r["alert_type"] for r in examples) != {"R01", "R09", "R10"}:
        raise ValueError("Expected three persisted operational alert types")
    if len(registry.catalog()) != 14:
        raise ValueError("Toolkit contracts are incomplete")
    return registry, examples, before


def walk(registry, alert_id):
    ctx = registry.establish(alert_id, identity="phase5-readonly-demo", include_owned=True)
    results, calls = {}, {}

    def execute(name, args, label=None):
        key = label or name
        calls[key] = (name, args, ctx)
        output = registry.execute(name, args, ctx)
        if output.status in {"error", "invalid_input", "permission_denied", "not_found"}:
            raise ValueError(f"Demo {key} failed: {output.error}")
        results[key] = output.model_dump(mode="json")
        return output.data or {}

    alert = execute("get_alert", {"alert_id": alert_id})["alert"]
    cid, aid = alert["customer_id"], alert["account_id"]
    span = {"start_date": alert["observation_start"], "end_date": alert["observation_end"]}
    execute("get_customer_profile", {"customer_id": cid})
    execute("get_account_details", {"account_id": aid})
    execute("get_transactions", {"account_id": aid, **span, "limit": 10})
    calc = {"account_id": aid, **span}
    stats = execute("calculate_statistics", calc)
    execute("compare_activity", {"account_id": aid, "observation_start": span["start_date"],
                                "observation_end": span["end_date"], "baseline_start": alert["baseline_start"],
                                "baseline_end": alert["baseline_end"]})
    profiles = execute("get_financial_profile", {"customer_id": cid})
    if profiles["profiles"]:
        pid = profiles["profiles"][0]["financial_profile_id"]
        execute("get_financial_profile", {"customer_id": cid, "financial_profile_id": pid, "limit": 10},
                label="financial_profile_references")
    execute("get_kyc_documents", {"customer_id": cid, "limit": 12})
    execute("get_customer_complaints", {"customer_id": cid, "start_date": "2025-01-01", "end_date": span["end_date"]})
    execute("get_related_accounts", {"account_id": aid, **span, "limit": 12})
    execute("build_transaction_graph", {"root_account_id": aid, **span, "max_nodes": 25, "max_edges": 40})
    tx_ref = {"source_type": "transaction", "record_id": alert["triggering_transaction_id"]}
    verified = execute("verify_evidence", {"claim_type": "transaction_exists", "source_references": [tx_ref]})
    calculated = execute("verify_evidence", {"claim_type": "transaction_count", "calculation_parameters": calc,
                                            "claimed_value": stats["figures"]["attempts"]}, "verify_transaction_count")
    if verified["verification_status"] != "verified" or calculated["verification_status"] != "verified":
        raise ValueError("A demonstration fact did not verify")

    original = results["get_alert"]["data"]
    primary = next(row for row in original["rule_hits"] if row["rule_id"] == alert["alert_type"])
    observed = primary["observed_values"]
    field = {"R01": "amount_centimes", "R09": "complaint_count", "R10": "receipts_centimes"}[alert["alert_type"]]
    claimed = len(observed["complaints"]) if field == "complaint_count" else observed[field]
    operational = execute("verify_evidence", {
        "claim_type": "rule_observation", "field": field, "claimed_value": claimed,
        "source_references": [{"source_type": "monitoring_rule_hit", "record_id": primary["rule_hit_id"]}],
    }, "verify_rule_observation")
    if operational["verification_status"] != "verified":
        raise ValueError(f"Rule observation did not verify: {operational['verification_status']}")
    return {
        "alert_id": alert_id, "alert_type": alert["alert_type"], "priority": alert["priority"],
        "as_of": ctx.as_of.isoformat(), "results": results,
        "evidence_summary": {"rule": field, "independently_retrieved_value": operational["retrieved_value"],
                             "count": calculated["retrieved_value"], "decision": None},
    }, ctx, calls


def audit_demo(registry, demo, context):
    references = {}
    for result in demo["results"].values():
        for raw in result["source_references"]:
            ref = Source.model_validate(raw)
            references[ref.source_type, ref.record_id] = ref
    unique = list(references.values())
    with connect(registry.reader) as connection:
        repo = ToolkitRepository(connection)
        resolved = [row for start in range(0, len(unique), context.limits.max_references)
                    for row in repo.resolve(unique[start:start + context.limits.max_references], context)]
    unavailable = [r for r in resolved if r["state"] != "available"]
    if unavailable:
        raise ValueError(f"{len(unavailable)} emitted references did not resolve for {demo['alert_type']}")
    results = demo["results"]
    for row in results["get_transactions"]["data"]["transactions"]:
        from datetime import datetime
        if datetime.fromisoformat(row["timestamp"]) >= context.as_of:
            raise ValueError("Future transaction escaped the demo cutoff")
    for tool, group, fields in (
        ("get_financial_profile", "profiles", ("available_from","profile_period_end")),
        ("get_kyc_documents", "documents", ("submission_date","verification_date")),
        ("get_customer_complaints", "complaints", ("submission_date","resolution_date")),
    ):
        for row in results[tool]["data"][group]:
            if any(row[field] and row[field] > context.safe_day.isoformat() for field in fields):
                raise ValueError("Date-only record escaped the demo cutoff")
    return len(unique)


def audit_access(registry, context):
    unauthorized = registry.execute("get_account_details", {"account_id": "OUTSIDE-SCOPE"}, context)
    tampered = registry.execute("get_account_details", {"account_id": "OUTSIDE-SCOPE"},
                                context.model_copy(update={"account_ids": ("OUTSIDE-SCOPE",)}))
    with connect(registry.reader) as connection:
        denied = connection.execute(text("""
           SELECT NOT has_table_privilege(current_user,(
                 SELECT c.oid FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                 WHERE n.nspname='banking' AND c.relname='transactions'
              ),'SELECT') AND NOT has_schema_privilege(current_user,(
                 SELECT oid FROM pg_catalog.pg_namespace WHERE nspname='toolkit_draft'
              ),'USAGE')
        """)).scalar_one()
    if not denied or unauthorized.status != "permission_denied" or tampered.status != "permission_denied":
        raise ValueError("The toolkit access boundary did not hold")
    return {"unauthorized_scope_denied": True, "modified_context_denied": True, "raw_ledger_and_draft_denied": True}


def benchmark(registry, calls, examples, repeats=3):
    samples = defaultdict(list)
    counts = defaultdict(set)
    queries = defaultdict(list)
    # The first completed demonstration is the warm-up. Use the same inputs for the measured calls.
    for label, (tool, args, context) in calls.items():
        for _ in range(repeats):
            result = registry.execute(tool, args, context)
            if result.status in {"error", "invalid_input", "permission_denied"}:
                raise ValueError(f"Benchmark {label} failed")
            samples[label].append(result.metadata.execution_time_ms)
            counts[label].add(result.metadata.record_count)
            queries[label].append(result.metadata.query_count)
    for _ in range(repeats):
        started = perf_counter()
        batch = [walk(registry, row["alert_id"])[0] for row in examples]
        samples["complete_three_alert_demonstration"].append((perf_counter() - started) * 1000)
        counts["complete_three_alert_demonstration"].add(sum(len(item["results"]) for item in batch))
    return {name: {"min_ms": round(min(values), 3), "median_ms": round(median(values), 3),
                   "p95_ms": round(sorted(values)[ceil(.95 * len(values)) - 1], 3),
                   "repetitions": len(values), "record_counts": sorted(counts[name]),
                   "query_counts": sorted(set(queries[name]))} for name, values in samples.items()}
