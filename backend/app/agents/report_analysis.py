"""Compose case prose from scoped tool records and independently checked facts."""
from datetime import datetime
from decimal import Decimal

from app.monitoring.config import load_config
from app.monitoring.rules.base import ratio
from app.tools.context import ZONE


def dzd(cents):
    return f"DZD {Decimal(cents) / 100:,.2f}"


def period(start, end):
    def local_date(value):
        instant = datetime.fromisoformat(value)
        return instant.astimezone(ZONE).date() if instant.tzinfo else instant.date()
    return f"{local_date(start)} to {local_date(end)} (Algeria time, end exclusive)"


def days(start, end):
    return Decimal(str((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())) / 86400


def trigger_context(data):
    alert = data.get("alert", {})
    rule = alert.get("alert_type")
    hit = next((hit for hit in data.get("rule_hits", []) if hit["rule_id"] == rule), {})
    anchor = next((tx for tx in data.get("supporting_transactions", [])
                   if tx.get("transaction_id") == alert.get("triggering_transaction_id")), {})
    config = load_config() if alert.get("configuration_hash") else None
    spec = config.rules.get(rule) if config and config.digest == alert["configuration_hash"] else None
    return {"rule": rule, "hit": hit.get("rule_hit_id"), "method": hit.get("comparison_method"),
            "reason": alert.get("trigger_reason"), "observed": hit.get("observed_values", {}),
            "baseline": hit.get("baseline_values", {}), "anchor": {key: anchor.get(key) for key in (
                "transaction_id", "sender_account_id", "receiver_account_id", "amount_centimes", "transaction_status")},
            "account": alert.get("account_id"), "minimum_count": spec.min_observed if spec else None,
            "minimum_amount": spec.min_amount_centimes if spec else None,
            "minimum_ratio": spec.ratio_bps if spec else None, "minimum_share": spec.share_bps if spec else None,
            "rapid_hours": spec.rapid_hours if spec else None}


def anchor_arguments(alert):
    return {"claim_type": "transaction_exists", "source_references": [{
        "source_type": "transaction", "record_id": alert["triggering_transaction_id"]}]}


def transaction_context(alert, stats, comparison, graph):
    figures = ("attempts", "completed", "external_inflow_centimes", "external_outflow_centimes", "net_external_centimes", "internal_transfers")
    def aggregate(data):
        return {key: data.get("figures", {})[key] for key in figures if key in data.get("figures", {})}
    analytics = graph.get("analytics", {})
    root = analytics.get("node_metrics", {}).get(f'account:{alert.get("account_id")}', {})
    return {"observation": aggregate(stats), "baseline": aggregate(comparison.get("baseline", {})),
            "comparison_sufficient": comparison.get("sufficient"),
            "rate_bps": {key: value["daily_rate_change_bps"]
                         for key, value in comparison.get("differences", {}).items()},
            "graph": {"root": root, "relationships": len(graph.get("edges", [])),
                      "repeated": analytics.get("repeated_directed_relationships", 0),
                      "truncated": graph.get("metadata", {}).get("truncated"),
                      "sampled": graph.get("metadata", {}).get("transaction_edges_truncated")} if graph else {}}


def customer_context(profile):
    customer = profile.get("customer") or {}
    declaration = profile.get("declarations") or {}
    return {"occupation": declaration.get("declared_occupation") or customer.get("occupation"),
            "customer_type": customer.get("customer_type"), "income": declaration.get("declared_monthly_income_centimes"),
            "income_source": declaration.get("declared_income_source") or customer.get("income_source"),
            "kyc_status": (profile.get("simulated_verification") or {}).get("verification_status"),
            "expected_count": declaration.get("expected_transaction_count")}


def trigger_text(t):
    rule, observed, old = t.get("rule"), t.get("observed", {}), t.get("baseline", {})
    def deviation(value, threshold):
        return f" ({(Decimal(value-threshold)*100/threshold):+.1f}% versus the threshold)" if threshold else ""
    if rule == "R01" and "threshold_centimes" in observed:
        value, threshold = observed["amount_centimes"], observed["threshold_centimes"]
        return f"R01 flagged a completed transaction of {dzd(value)} against an account-specific threshold of {dzd(threshold)}{deviation(value, threshold)}."
    if rule == "R09" and "complaints" in observed:
        count, threshold = len(observed["complaints"]), t.get("minimum_count")
        return (f"R09 flagged {count} transaction-linked complaint(s) first available in the window. "
                + (f"The configured minimum was {threshold}{deviation(count, threshold)}. " if threshold else "The matching configured minimum was unavailable. ")
                + "This rule uses complaint availability and has no historical-rate threshold. A complaint is a reported claim.")
    if rule == "R10" and "rate_ratio_bps" in observed:
        rate, minimum = observed["rate_ratio_bps"], t.get("minimum_ratio")
        details = (f"The trigger required {t['minimum_count']} receipt(s), {dzd(t['minimum_amount'])}, and a daily-rate ratio of "
                   f"{Decimal(minimum)/100:.1f}% of baseline{deviation(rate, minimum)}. " if minimum is not None else
                   "The matching configured trigger thresholds were unavailable. ")
        movement = (f"The normalized receipts rate was {(Decimal(rate)-10000)/100:+.1f}% versus baseline. "
                    if old["receipts_centimes"] else "A relative change is undefined with zero historical receipts. ")
        return (f"R10 flagged {observed['receipts']} business receipts totalling {dzd(observed['receipts_centimes'])}, "
                f"versus {dzd(old['receipts_centimes'])} in the earlier window. " + movement + details)
    def measures(values):
        return ", ".join(f'{key.removesuffix("_centimes").removesuffix("_bps").replace("_", " ")} '
                         + (dzd(value) if key.endswith("_centimes") else f"{Decimal(value)/100:.2f}%" if key.endswith("_bps") else str(value))
                         for key, value in values.items() if type(value) is int)
    trigger = t.get("reason") or "The recorded rule trigger was unavailable."
    if t.get("method"):
        trigger += f" Recorded comparison: {t['method']}."
    for title, values in (("Observed", observed), ("Historical", old)):
        if measured := measures(values):
            trigger += f" {title} metrics: {measured}."
    if not observed:
        return trigger
    if t.get("minimum_count") is None:
        return trigger + " The matching rule configuration was unavailable; configured thresholds could not be confirmed."
    minimum = t["minimum_count"]
    rate, share = t["minimum_ratio"], t["minimum_share"]
    def percentage(value):
        return f"{Decimal(value)/100:.2f}%"
    def threshold(label, value, limit):
        return f"{label} was {percentage(value)} against a threshold of {percentage(limit)}{deviation(value, limit)}."
    comparisons = []
    if rule in ("R02", "R03", "R05", "R08"):
        field = {"R02": "rate_ratio_bps", "R03": "ratio_bps",
                 "R05": "outflow_rate_ratio_bps", "R08": "rate_ratio_bps"}[rule]
        if field in observed:
            comparisons.append(threshold("Observed ratio to its comparison base", observed[field], rate))
    if rule in ("R04", "R05", "R06", "R07"):
        field = {"R04": "attempt_share_bps", "R05": "paired_amount_ratio_bps",
                 "R06": "variation_bps", "R07": "share_bps"}[rule]
        if field in observed:
            comparisons.append(threshold(field.removesuffix("_bps").replace("_", " ").capitalize(), observed[field], share))
    if rule == "R07" and "share_bps" in old and "share_bps" in observed:
        if old["share_bps"]:
            comparisons.append(threshold("Unsuccessful-attempt share relative to its baseline",
                                         ratio(observed["share_bps"], old["share_bps"]), rate))
        else:
            comparisons.append("The earlier unsuccessful-attempt share was zero, so a relative baseline deviation is undefined.")
    if rule in ("R03", "R04", "R05"):
        comparisons.append(f"The configured amount floor was {dzd(t['minimum_amount'])}."
                           + (f" The credit and debit had to occur within {t['rapid_hours']} hours." if rule == "R05" else ""))
    comparisons.append(f"The configured minimum qualifying movement count was {minimum}.")
    return " ".join([trigger, *comparisons])


REVIEW = {
    "R01": ("legitimate_exceptional_income", "The movement could represent a documented one-off payment; its amount alone does not establish the purpose.",
            "Obtain the payment instruction, source-of-funds documentation and counterparty purpose."),
    "R09": ("payment_processing_issue", "A posting or merchant error could explain the complaint; the complaint alone does not establish its cause.",
            "Compare authorization, posting and merchant records with the complaint and any reversal."),
    "R10": ("commercial_activity", "A legitimate settlement cycle or seasonal sales could explain higher receipts; the increase alone does not explain the source.",
            "Reconcile incoming settlements with invoices, sales records and the declared business activity."),
}


def fallback_review(rule):
    name, rationale, missing = REVIEW.get(rule, ("incomplete_records",
        "Incomplete records could explain the apparent discrepancy. This possibility remains untested.",
        "Obtain the underlying records and reconcile the monitored movement against the account history."))
    return {"hypothesis": name, "rationale": rationale, "support": [], "contradiction": [], "missing": missing}


def compose(alert, context, checks, citations, facts):
    t, customer, activity = (context.get(key, {}) for key in ("trigger", "customer", "transactions"))
    observed, historic = activity.get("observation", {}), activity.get("baseline", {})
    trigger = trigger_text(t | {"reason": t.get("reason") or alert.get("trigger_reason")})
    summary = [trigger + (f" Monitoring rule trace {t['hit']}." if t.get("hit") else "")]
    financial, profile, relationships = [], [], []
    for title, start, end in (("Observation", "observation_start", "observation_end"), ("Baseline", "baseline_start", "baseline_end")):
        if alert.get(start) and alert.get(end):
            financial.append(f"{title}: {period(alert[start], alert[end])}.")
    if "attempts" in observed and "attempts" in historic and all(alert.get(k) for k in (
            "observation_start", "observation_end", "baseline_start", "baseline_end")):
        a, b = observed["attempts"], historic["attempts"]
        active = days(alert["observation_start"], alert["observation_end"])
        prior = days(alert["baseline_start"], alert["baseline_end"])
        if active > 0 and prior > 0:
            rate = activity.get("rate_bps", {}).get("attempts")
            comparison = (f"{a} attempts across {active:g} days ({a/active:.2f}/day), versus {b} across {prior:g} days "
                          f"({b/prior:.2f}/day). ")
            comparison += (f"The daily rate changed by {Decimal(rate)/100:+.2f}%." if rate is not None else
                           "A percentage comparison is undefined without a usable nonzero baseline.")
            if activity.get("comparison_sufficient") is False:
                comparison += " The toolkit flagged insufficient comparison history."
            financial.append(comparison)
            if activity.get("comparison_sufficient"):
                summary.append(comparison)
    anchor, account = t.get("anchor", {}), t.get("account")
    if anchor.get("transaction_id") and account:
        direction = ("incoming" if anchor["receiver_account_id"] == account else "outgoing" if
                     anchor["sender_account_id"] == account else "unresolved")
        status = anchor.get("transaction_status")
        financial.append(f"Triggering transaction {anchor['transaction_id']} was {direction} relative to {account}"
                         + (f" and recorded at {dzd(anchor['amount_centimes'])}" if anchor.get("amount_centimes") is not None else "")
                         + (f" with status {status}." if status else "."))
    if all(k in observed for k in ("external_inflow_centimes", "external_outflow_centimes", "net_external_centimes")):
        inflow, outflow, net = (observed[k] for k in ("external_inflow_centimes", "external_outflow_centimes", "net_external_centimes"))
        financial.append(f"Complete scoped aggregates for the observation window show external inflows of {dzd(inflow)}, "
                         f"external outflows of {dzd(outflow)}, and net external flow of {dzd(net)}. "
                         "Transfers between the customer's own accounts are excluded. External flow is not profit or income.")
        if "external_inflow_centimes" in historic:
            financial.append(f"The baseline recorded external inflows of {dzd(historic['external_inflow_centimes'])} "
                             f"and outflows of {dzd(historic['external_outflow_centimes'])}. Totals cover different window lengths.")
            if activity.get("comparison_sufficient"):
                changes = [
                    f"{label} {Decimal(rate)/100:+.2f}%"
                    for field, label in (("external_inflow_centimes", "inflow"), ("external_outflow_centimes", "outflow"))
                    if (rate := activity.get("rate_bps", {}).get(field)) is not None
                ]
                if changes:
                    financial.append("After normalizing for window length, daily external flow changed versus baseline: "
                                     + ", ".join(changes) + ". A change in gross movements does not explain its source.")
    if customer.get("occupation"):
        profile.append(f"The recorded activity was {customer['occupation']}."
                       + (f" The declared income source was {customer['income_source']}." if customer.get("income_source") else ""))
    if customer.get("expected_count") is not None:
        profile.append(f"Historical KYC expected {customer['expected_count']} transaction(s) per month. "
                       "Check the observed transaction types and channels against the declaration before inferring a difference in activity.")
    if customer.get("income") is not None:
        profile.append(f"Historical KYC recorded declared monthly income of {dzd(customer['income'])}.")
        if "external_inflow_centimes" in observed:
            profile.append("Compare the nature and regularity of incoming payments with the declared activity. The observation-window "
                           "inflow includes movements other than income, so it cannot by itself establish a discrepancy with the monthly declaration.")
    graph = activity.get("graph") or {}
    if graph:
        root = graph.get("root", {})
        relationships.append(f"The graph retained {graph['relationships']} directed relationships and {graph['repeated']} repeated directed relationships.")
        if root:
            relationships.append(f"For the alert account, retained edges show {root['incoming_transactions']} incoming and "
                                 f"{root['outgoing_transactions']} outgoing completed movements, totalling {dzd(root['incoming_centimes'])} "
                                 f"and {dzd(root['outgoing_centimes'])}, respectively.")
        relationships.append("Graph metrics describe the retained scoped slice; use the transaction aggregates for complete window totals. "
                             "Boundary accounts are not traversed and repeated links do not establish transaction purpose or wrongdoing.")
        if graph["truncated"] or graph["sampled"]:
            relationships.append("The graph reached a relationship or transaction-display limit.")
    return {"summary": summary, "profile": profile, "financial": financial, "relationships": relationships,
            "hypotheses": checks, "citations": citations,
            "next_steps": [REVIEW.get(t.get("rule"), (None, None, "Reconcile the alert evidence against source records."))[2],
                           "Resolve unsupported or contradictory observations and confirm the relevance of cited provisions with compliance before review."],
            "conclusion": (f"The investigation retained {len(facts)} independently verified observation(s). "
                           "The records support further review of the monitoring signal. Transaction purpose, the competing explanation "
                           "and any institution-specific regulatory applicability remain subject to human review.")}
