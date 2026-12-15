from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.helpers import require_all_accounts, source
from app.tools.schemas import AlertOut

KINDS = {"customer_id": "customer", "account_id": "account", "kyc_id": "kyc_profile",
         "financial_profile_id": "financial_profile", "complaint_id": "complaint", "document_id": "document"}


def get_alert(repo, args, ctx, registry):
    require_all_accounts(repo, ctx)
    row = repo.alert(ctx.alert_id, ctx.as_of, ctx.limits.max_references)
    if not row:
        raise ToolError("not_found", "alert_cutoff", "The alert is unavailable at this cutoff.")
    hits, transactions, raw = (row.pop(key) for key in ("rule_hits", "transactions", "references"))
    count = row.pop("transaction_reference_count")
    related = [source(kind, entry[key], ctx) for entry in raw for key, kind in KINDS.items() if entry.get(key)]
    refs = [source("alert", ctx.alert_id, ctx), *related,
            *(source("monitoring_rule_hit", hit["rule_hit_id"], ctx) for hit in hits)]
    refs.extend(source("transaction", t["transaction_id"], ctx) for t in transactions)
    limitations = ["Monitoring observations are review prompts. A status transition history is unavailable."]
    if count > len(transactions):
        limitations.append("The normalized transaction list is capped; the rule-hit traces retain their original transaction IDs.")
    return Answer(AlertOut(alert=row, rule_hits=hits, related_records=related,
                           supporting_transactions=transactions, transaction_reference_count=count), refs,
                  limitations, status="partial" if count > len(transactions) else "success", more=count > len(transactions))
