from collections import Counter
from datetime import datetime

from app.monitoring.feature_extractor import Movement, percentile, summarize
from app.tools.base import Answer
from app.tools.context import ZONE
from app.tools.exceptions import ToolError
from app.tools.helpers import evidence_set, scoped_accounts, source, window
from app.tools.schemas import StatsOut


def all_rows(repo, scope, bounds, ctx, filters=None):
    rows = repo.activity(scope, *bounds, filters or {}, ctx.limits.max_aggregate_rows + 1)
    if len(rows) > ctx.limits.max_aggregate_rows:
        raise ToolError("insufficient_data", "aggregate_limit", "The complete input exceeds the aggregation cap. Use a narrower period.")
    return rows


def calculate(repo, scope, bounds, grouping, ctx):
    rows = all_rows(repo, scope, bounds, ctx)
    owners = dict.fromkeys(scope, ctx.customer_id)
    movements = []
    for row in reversed(rows):
        items = {key: row[key] for key in Movement.__dataclass_fields__}
        items["timestamp"] = datetime.fromisoformat(row["timestamp"])
        for aid in (row["sender_account_id"], row["receiver_account_id"]):
            if aid is not None:
                owners[aid] = ctx.customer_id if row["own_transfer"] else owners.get(aid, f"peer:{aid}")
        movements.append(Movement(**items))
    values = summarize(movements, set(scope), owners)

    def period_counts(form):
        result = Counter(t.timestamp.astimezone(ZONE).strftime(form) for t in movements)
        return dict(sorted(result.items()))

    data = {
        "attempts": len(rows), "completed": values.statuses["completed"], "failed": values.statuses["failed"],
        "rejected": values.statuses["rejected"], "external_inflow_centimes": values.inflow,
        "external_outflow_centimes": values.outflow, "net_external_centimes": values.inflow - values.outflow,
        "internal_transfers": len(values.own_ids), "monetary_count": len(values.amounts),
        "monetary_amount_sum_centimes": sum(values.amounts),
        "observed_salary_frequency": sum(t.transaction_type == "Salary payment" for t in values.incoming),
        "observed_business_activity": any(t.transaction_type in {"Business revenue", "Business operating expense"} for t in values.monetary)
        or any(t.merchant_id for t in values.incoming), "mean_centimes": values.mean if values.amounts else None,
        "median_centimes": values.median if values.amounts else None,
        "minimum_centimes": values.amounts[0] if values.amounts else None,
        "maximum_centimes": values.max_amount if values.amounts else None,
        "percentiles_centimes": {str(p): percentile(values.amounts, p) if values.amounts else None for p in (25, 75, 95)},
        "unique_counterparties": len(values.counterparty_rows), "completed_channels": dict(values.channels),
        "transaction_types": dict(Counter(t.transaction_type for t in movements)),
        "daily_attempts": period_counts("%Y-%m-%d") if grouping in ("daily", "both") else {},
        "monthly_attempts": period_counts("%Y-%m") if grouping in ("monthly", "both") else {},
    }
    provenance = evidence_set(rows, scope, bounds, {}, ctx, "completed-centimes-own-excluded-v1")
    return StatsOut(figures=data, provenance=provenance), set(values.counterparty_rows)


def calculate_statistics(repo, args, ctx, registry):
    result, _ = calculate(repo, scoped_accounts(args, ctx), window(args.start_date, args.end_date, ctx), args.grouping, ctx)
    sample = result.provenance.sample_transaction_ids
    return Answer(result, [source("transaction", i, ctx) for i in sample],
                  ["Only reference samples are embedded. The source-set descriptor resolves the complete input."],
                  status="success" if result.figures["attempts"] else "no_data", count=result.figures["attempts"])
