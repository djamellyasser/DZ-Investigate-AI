from datetime import datetime, timedelta

from app.tools.base import Answer

from app.tools.exceptions import ToolError
from app.tools.helpers import instant, require_all_accounts, scoped_accounts, source, window
from app.tools.schemas import ClaimOut
from app.tools.statistics_tools import all_rows, calculate

FIELDS = {
    "transaction_amount": ("transaction", "amount_centimes"),
    "transaction_timestamp": ("transaction", "timestamp"),
    "transaction_status": ("transaction", "transaction_status"),
    "kyc_verification_status": ("kyc_profile", "verification_status"),
    "account_owner": ("account", "customer_id"),
    "complaint_reference": ("complaint", "transaction_id"),
}
CUSTOMER_FIELDS = {"first_name", "last_name", "wilaya", "municipality", "customer_type", "occupation",
                   "employment_status", "monthly_income_centimes", "income_source", "registration_date"}
AGGREGATES = {"attempts", "completed", "failed", "rejected", "external_inflow_centimes", "external_outflow_centimes",
              "net_external_centimes", "internal_transfers", "mean_centimes", "median_centimes", "unique_counterparties"}
SNAPSHOTS = {"completed_transaction_count": "completed", "failed_transaction_count": "failed",
             "rejected_transaction_count": "rejected", "observed_average_monthly_inflow_centimes": "external_inflow_centimes",
             "observed_average_monthly_outflow_centimes": "external_outflow_centimes",
             "median_transaction_amount_centimes": "median_centimes", "own_account_transfer_count": "internal_transfers",
             "unique_counterparty_count": "unique_counterparties", "observed_salary_frequency": "observed_salary_frequency",
             "observed_business_activity": "observed_business_activity", "monthly_transaction_count": "attempts",
             "observed_average_transaction_amount_centimes": "mean_centimes"}


def resolve(repo, refs, ctx):
    if len(refs) > ctx.limits.max_references:
        raise ToolError("invalid_input", "reference_limit", "The evidence reference cap was exceeded.")
    if any(ref.availability_cutoff is not None and ref.availability_cutoff > ctx.as_of for ref in refs):
        raise ToolError("permission_denied", "reference_cutoff", "A reference claims a later cutoff than authorized.")
    return repo.resolve(refs, ctx) if refs else []


def comparable(actual, claimed, timestamp):
    if timestamp:
        try:
            expected = datetime.fromisoformat(claimed)
            return expected.tzinfo is not None and datetime.fromisoformat(actual) == expected
        except (TypeError, ValueError):
            return False
    return type(actual) is type(claimed) and actual == claimed


def monitoring_observation(repo, record, field, ctx):
    hit = record["result"]
    period = hit["observation_period"]
    bounds = window(datetime.fromisoformat(period["start"]), datetime.fromisoformat(period["end"]), ctx)
    scope = (hit["account_id"],)
    if not set(scope) <= set(ctx.account_ids):
        return None
    rule = record["rule_id"]
    if rule == "R01" and field == "amount_centimes":
        stats, _ = calculate(repo, scope, bounds, "none", ctx)
        return stats.figures["maximum_centimes"]
    if rule == "R10" and field in {"receipts_centimes", "receipts"}:
        rows = all_rows(repo, scope, bounds, ctx, {"transaction_status": "completed", "direction": "incoming"})
        receipts = [t for t in rows if not t["own_transfer"] and (t["merchant_id"] or t["transaction_type"] == "Business revenue")]
        return len(receipts) if field == "receipts" else sum(t["amount_centimes"] for t in receipts)
    if rule == "R09" and field == "complaint_count":
        ids = {r["identifier"] for r in hit["supporting_record_references"] if r["kind"] == "complaint"}
        return sum(c["complaint_id"] in ids and c["account_id"] in scope and c["transaction_id"] is not None and
                   instant(datetime.fromisoformat(c["submission_date"]).date()) >= bounds[0] and
                   instant(datetime.fromisoformat(c["submission_date"]).date()) < bounds[1]
                   for c in repo.history.complaints(ctx.customer_id, as_of=ctx.date_cutoff))
    return None


def verify_evidence(repo, args, ctx, registry):
    kind = args.claim_type
    if kind == "regulatory_citation":
        from app.tools.regulatory_tools import verify_regulatory
        return verify_regulatory(repo, args, ctx)
    refs = args.source_references
    results = resolve(repo, refs, ctx)
    confirmed = [source(ref.source_type, ref.record_id, ctx, ref.field) for ref, result in zip(refs, results, strict=True)
                 if result["state"] == "available"]
    missing = [source(ref.source_type, ref.record_id, ctx, ref.field) for ref, result in zip(refs, results, strict=True)
               if result["state"] != "available"]
    availability = {ref.record_id: result["state"] for ref, result in zip(refs, results, strict=True)}
    state, value, method = "not_verifiable", None, "typed operational record lookup"
    computed = False
    if missing:
        state = "partially_verified" if confirmed else "unavailable_at_cutoff" if "unavailable_at_cutoff" in availability.values() else "missing_source"
    elif kind in {"transaction_count", "financial_aggregate"} and args.calculation_parameters:
        p = args.calculation_parameters
        if p.account_id and p.account_id not in ctx.account_ids or p.customer_id and p.customer_id != ctx.customer_id:
            raise ToolError("permission_denied", "calculation_scope", "Calculation scope is unauthorized.")
        metric = "attempts" if kind == "transaction_count" else args.field
        if metric in AGGREGATES:
            result, _ = calculate(repo, scoped_accounts(p, ctx), window(p.start_date, p.end_date, ctx), p.grouping, ctx)
            method = "independent completed-movement aggregation"
            availability["source_set"] = result.provenance.model_dump(mode="json")
            value, computed = result.figures[metric], True
            confirmed.extend(source("transaction", i, ctx) for i in result.provenance.sample_transaction_ids)
    elif len(results) == 1:
        record, source_kind = results[0]["record"], refs[0].source_type
        if kind in FIELDS:
            expected, key = FIELDS[kind]
            if source_kind == expected and key in record:
                value, computed = record[key], True
        elif (kind, source_kind) in {("transaction_exists", "transaction"), ("document_exists", "document")}:
            value, computed = True, True
            if kind == "transaction_exists":
                availability["movement"] = {key: record.get(key) for key in (
                    "transaction_id", "sender_account_id", "receiver_account_id", "amount_centimes", "transaction_status")}
        elif kind == "customer_field" and source_kind == "customer" and args.field in CUSTOMER_FIELDS:
            value, computed = record[args.field], True
        elif kind == "document_hash" and source_kind == "document":
            from app.data_pipeline.enrichment.provenance import canonical_json, content_hash

            value = content_hash(record["extracted_text"], canonical_json(record["structured_metadata"]))
            method = "SHA-256 recomputation from extracted text and canonical metadata"
            computed = True
            if value != record["content_hash"]:
                state = "contradicted"
        elif kind == "financial_profile_value" and source_kind == "financial_profile" and args.field in SNAPSHOTS:
            require_all_accounts(repo, ctx)
            p_start = datetime.fromisoformat(record["profile_period_start"]).date()
            p_end = datetime.fromisoformat(record["profile_period_end"]).date() + timedelta(days=1)
            computed_stats, _ = calculate(repo, ctx.account_ids, window(p_start, p_end, ctx), "none", ctx)
            value = computed_stats.figures[SNAPSHOTS[args.field]]
            if args.field in {"observed_average_monthly_inflow_centimes", "observed_average_monthly_outflow_centimes", "monthly_transaction_count"}:
                months = record["eligible_calendar_months"]
                value = (2 * value + months) // (2 * months) if months else 0
            if args.field == "observed_average_transaction_amount_centimes":
                count = computed_stats.figures["monetary_count"]
                total = computed_stats.figures["monetary_amount_sum_centimes"]
                value = (2 * total + count) // (2 * count) if count else 0
            if args.field == "median_transaction_amount_centimes" and value is None:
                value = 0
            method, computed = "independent source-period replay", True
        elif kind == "financial_profile_value" and source_kind == "financial_profile" and args.field == "declared_monthly_income_centimes":
            require_all_accounts(repo, ctx)
            day = datetime.fromisoformat(record["profile_period_end"]).date()
            version = repo.history.kyc(ctx.customer_id, as_of=instant(day + timedelta(days=1)) - timedelta(microseconds=1))
            if version is not None and version["kyc_id"] == record["declared_kyc_id"]:
                value, computed = version["declared_monthly_income_centimes"], True
                method = "historically applicable declared KYC lookup"
        elif kind == "rule_observation" and source_kind == "monitoring_rule_hit":
            value = monitoring_observation(repo, record, args.field, ctx)
            method, computed = "independent rule-window recomputation for a supported observable", value is not None
    expected = True if kind in {"transaction_exists", "document_exists"} and args.claimed_value is None else args.claimed_value
    if computed and state != "contradicted":
        if expected is None:
            state = "not_verifiable"
        else:
            state = "verified" if comparable(value, expected, kind == "transaction_timestamp") else "contradicted"
    contradiction = ["The independently retrieved or recomputed value differs from the claim or stored digest."] if state == "contradicted" else []
    output = ClaimOut(verification_status=state, claimed_value=expected, retrieved_value=value,
                      verified_source_references=confirmed[:ctx.limits.max_references], contradictions=contradiction,
                      missing_references=missing, historical_availability=availability, method=method,
                      limitations=["Verification is limited to structured factual comparisons. A resolved record alone does not verify its claim."])
    return Answer(output, output.verified_source_references, output.limitations,
                  status="partial" if state == "partially_verified" else "no_data" if missing else
                  "insufficient_data" if state == "not_verifiable" else "success", count=len(confirmed))
