from app.monitoring.rules.base import eligible, insufficient, largest, ratio, result
from app.monitoring.schemas import Reference


def references(ctx, include_financial=False):
    result_refs = [Reference(kind="kyc", identifier=ctx.kyc["kyc_id"])]
    if include_financial and ctx.financial:
        result_refs.append(Reference(kind="financial", identifier=ctx.financial["financial_profile_id"]))
    return result_refs


def income_discrepancy(ctx, spec):
    rule = "R03"
    if ctx.account.business:
        return result(rule, spec, ctx, availability="not_applicable", method="income comparison cohort", reason="Business activity uses its own baseline.")
    if not ctx.kyc or not ctx.kyc["declared_monthly_income_centimes"]:
        return result(rule, spec, ctx, availability="missing_information", method="available KYC declaration", reason="A usable historical income declaration is unavailable.")
    if not eligible(ctx, spec, len(ctx.past.monetary)) or ctx.past.income_months < spec.min_distinct_months:
        return insufficient(rule, spec, ctx, len(ctx.past.monetary))
    declared = ctx.kyc["declared_monthly_income_centimes"]
    flows = ctx.current.external_funding
    amount = sum(t.amount_centimes for t in flows)
    factor = ratio(amount, declared)
    return result(rule, spec, ctx, triggered=len(flows) >= spec.min_observed
                  and amount >= spec.min_amount_centimes and factor >= spec.ratio_bps,
                  method="external funding vs full monthly declaration with recurring-history gate",
                  observed={"external_funding_centimes": amount, "ratio_bps": factor,
                            "own_transfers_excluded": len(ctx.current.own_ids),
                            "available_snapshot_inflow_centimes": ctx.financial["observed_average_monthly_inflow_centimes"] if ctx.financial else None},
                  baseline={"declared_monthly_income_centimes": declared, "prior_income_months": ctx.past.income_months,
                            "kyc_verification_status": ctx.kyc["verification_status"]},
                  reason=f"External funding of {amount} centimes over {ctx.observed_days} days exceeded the comparison against the full monthly declaration of {declared} centimes.",
                  transactions=flows, historical=ctx.past.external_income, references=references(ctx, True),
                  anchor=largest(flows), strength=factor,
                  limitations=["Externally funded credits are not established income. The declaration may need updating."])


def kyc_inconsistency(ctx, spec):
    rule = "R08"
    if not ctx.kyc or not ctx.kyc["expected_transaction_count"]:
        return result(rule, spec, ctx, availability="missing_information", method="available KYC declaration", reason="An expected transaction frequency is unavailable.")
    if not eligible(ctx, spec, len(ctx.past.monetary)):
        return insufficient(rule, spec, ctx, len(ctx.past.monetary))
    expected = ctx.kyc["expected_transaction_count"]
    # Use the calendar month of the window start for the declaration rate.
    from calendar import monthrange

    days = monthrange(ctx.observation.start.year, ctx.observation.start.month)[1]
    items = ctx.current.monetary
    factor = ratio(len(items) * days, expected * ctx.observed_days)
    channels = sorted(set(ctx.current.channels) - set(ctx.kyc["expected_payment_channels"]))
    return result(rule, spec, ctx, triggered=len(items) >= spec.min_observed and factor >= spec.ratio_bps,
                  method="completed non-own transaction rate vs declared monthly count",
                  observed={"completed_non_own": len(items), "rate_ratio_bps": factor,
                            "undeclared_channels": channels, "days": ctx.observed_days},
                  baseline={"expected_monthly_count": expected, "kyc_verification_status": ctx.kyc["verification_status"]},
                  reason=f"Observed {len(items)} completed non-own movements over {ctx.observed_days} days against a declared expectation of {expected} per month.",
                  transactions=items, historical=ctx.past.monetary, references=references(ctx),
                  anchor=largest(items), strength=factor)




def disputed_transaction(ctx, spec):
    rule = "R09"
    complaints = [c for c in ctx.complaints if c["complaint_type"] in spec.complaint_types and c["transaction_id"] in ctx.complaints_transactions]
    transactions = [ctx.complaints_transactions[c["transaction_id"]] for c in complaints]
    return result(rule, spec, ctx, triggered=len(complaints) >= spec.min_observed,
                  method="transaction-linked complaint first available during observation",
                  observed={"complaints": [{key: c[key] for key in ("complaint_id", "complaint_type", "submission_date")}
                                            for c in complaints]}, baseline={"required": False},
                  reason=f"{len(complaints)} linked complaint(s) became available during the observation window.",
                  transactions=transactions, anchor=largest(transactions),
                  references=[Reference(kind="complaint", identifier=c["complaint_id"]) for c in complaints],
                  strength=15000 if complaints else 0,
                  limitations=["Submission has date granularity. The reported issue is a customer claim."])
