from app.monitoring.schemas import Reference, Result

NAMES = {
    "R01": ("Unusual transaction amount", "amount"), "R02": ("Transaction activity spike", "activity"),
    "R03": ("Declared income discrepancy", "amount"), "R04": ("Counterparty activity anomaly", "relationship"),
    "R05": ("Unusual fund movement", "amount"), "R06": ("Payment channel behavior change", "relationship"),
    "R07": ("Repeated payment failures", "operations"), "R08": ("KYC activity inconsistency", "activity"),
    "R09": ("Disputed transaction", "complaint"), "R10": ("Unusual business activity", "amount"),
}

GENERIC_LIMIT = "A monitoring signal warrants review. Legitimate explanations remain possible."


def result(rule, spec, ctx, *, triggered=False, availability="available", observed=None, baseline=None,
           method, reason, transactions=(), references=(), anchor=None, historical=(), strength=0, limitations=(),
           critical=False):
    name, family = NAMES[rule]
    aid = ctx.anchor_account(anchor) if anchor else ctx.account.account_id
    return Result(
        rule_id=rule, rule_version=spec.version, rule_name=name, family=family, entity_type=ctx.entity,
        entity_id=ctx.account.customer_id if ctx.entity == "customer" else ctx.account.account_id,
        account_id=aid, customer_id=ctx.account.customer_id, observation_period=ctx.observation,
        baseline_period=ctx.baseline, triggered=triggered, observed_value=observed or {}, baseline_value=baseline or {},
        comparison_method=method, technical_priority="CRITICAL" if critical else spec.priority, trigger_reason=reason,
        supporting_transaction_ids=sorted({t.transaction_id for t in transactions}),
        baseline_transaction_ids=sorted({t.transaction_id for t in historical}),
        supporting_record_references=[Reference(kind="customer", identifier=ctx.account.customer_id),
                                      Reference(kind="account", identifier=aid), *references],
        data_availability=availability, limitations=[GENERIC_LIMIT, *limitations],
        anchor_id=anchor.transaction_id if anchor else None, strength=min(strength, 50000),
    )


def eligible(ctx, spec, samples):
    return ctx.baseline_days >= ctx.min_baseline_days and samples >= spec.min_samples


def insufficient(rule, spec, ctx, samples):
    return result(rule, spec, ctx, availability="insufficient_data", method="minimum history gate",
                  reason="Insufficient comparable baseline history.",
                  observed={"observation_days": ctx.observed_days},
                  baseline={"days": ctx.baseline_days, "samples": samples, "min_samples": spec.min_samples})


def ratio(numerator, denominator):
    return numerator * 10000 // max(1, denominator)


def normalized_total(total, daily_baseline, ctx):
    return ratio(total * ctx.baseline_days, daily_baseline * ctx.observed_days)


def largest(rows):
    return max(rows, key=lambda t: (t.amount_centimes, t.timestamp, t.transaction_id), default=None)
