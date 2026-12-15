from itertools import chain
from datetime import timedelta

from app.monitoring.feature_extractor import percentile
from app.monitoring.rules.base import eligible, insufficient, largest, normalized_total, ratio, result


def unusual_amount(ctx, spec):
    rule, past, current = "R01", ctx.past, ctx.current
    if not eligible(ctx, spec, len(past.amounts)):
        return insufficient(rule, spec, ctx, len(past.amounts))
    anchor = largest(current.monetary)
    quantile = percentile(past.amounts, spec.percentile)
    threshold = max(spec.min_amount_centimes, quantile * spec.ratio_bps // 10000,
                    past.median + spec.mad_multiplier * past.mad if spec.method == "mad" else 0)
    value = anchor.amount_centimes if anchor else 0
    triggered = value >= threshold and anchor is not None
    return result(rule, spec, ctx, triggered=triggered, method=f"{spec.method} with percentile and amount floors",
                  observed={"amount_centimes": value, "threshold_centimes": threshold},
                  baseline={"median_centimes": past.median, "mad_centimes": past.mad, "mean_centimes": past.mean,
                            "stddev_centimes": past.stddev, "percentile": spec.percentile,
                            "percentile_centimes": quantile, "samples": len(past.amounts)},
                  reason=f"Completed transaction of {value} centimes compared with an account threshold of {threshold}.",
                  anchor=anchor, transactions=[anchor] if triggered else (), historical=past.monetary if triggered else (),
                  strength=ratio(value, threshold))


def activity_spike(ctx, spec):
    rule, past, current = "R02", ctx.past, ctx.current
    if not eligible(ctx, spec, len(past.completed)):
        return insufficient(rule, spec, ctx, len(past.completed))
    value = len(current.completed)
    factor = normalized_total(value, len(past.completed), ctx)
    return result(rule, spec, ctx, triggered=value >= spec.min_observed and factor >= spec.ratio_bps,
                  method="completed daily rate ratio",
                  observed={"completed": value, "failed": current.statuses["failed"], "rejected": current.statuses["rejected"],
                            "days": ctx.observed_days, "rate_ratio_bps": factor},
                  baseline={"completed": len(past.completed), "failed": past.statuses["failed"],
                            "rejected": past.statuses["rejected"], "days": ctx.baseline_days},
                  reason=f"{value} completed attempts over {ctx.observed_days} days compared with {len(past.completed)} over {ctx.baseline_days} earlier days.",
                  transactions=current.completed, historical=past.completed, anchor=largest(current.completed), strength=factor)


def counterparty_anomaly(ctx, spec):
    rule, past, current = "R04", ctx.past, ctx.current
    if not eligible(ctx, spec, len(past.monetary)):
        return insufficient(rule, spec, ctx, len(past.monetary))
    new = sorted(current.counterparty_rows.keys() - past.counterparty_rows.keys())
    movements = list(chain.from_iterable(current.counterparty_rows[key] for key in new))
    visits = sum(map(len, current.counterparty_rows.values()))
    share = ratio(len(movements), visits)
    total = sum(t.amount_centimes for t in movements)
    hit = len(movements) >= spec.min_observed and share >= spec.share_bps and total >= spec.min_amount_centimes
    return result(rule, spec, ctx, triggered=hit, method="new peer exposure share plus completed-value floor",
                  observed={"new_counterparty_count": len(new), "new_counterparties": new,
                            "unique_counterparty_count": len(current.counterparty_rows), "attempt_share_bps": share,
                            "completed_amount_centimes": total}, baseline={"counterparties": len(past.counterparty_rows)},
                  reason=f"{len(movements)} completed movements totalling {total} centimes involved {len(new)} previously unseen account peers.",
                  transactions=movements, historical=past.monetary, anchor=largest(movements), strength=2 * share,
                  limitations=["The visible ledger does not cover external counterparty history."])


def fund_movement(ctx, spec):
    rule, past, current = "R05", ctx.past, ctx.current
    if not eligible(ctx, spec, len(past.monetary)) or not past.outflow:
        return insufficient(rule, spec, ctx, len(past.monetary))
    factor = normalized_total(current.outflow, past.outflow, ctx)
    pairs = [(credit, debit, ratio(debit.amount_centimes, credit.amount_centimes))
             for credit in current.incoming for debit in current.outgoing
             if timedelta(0) < debit.timestamp - credit.timestamp <= timedelta(hours=spec.rapid_hours)
             and credit.amount_centimes >= spec.min_amount_centimes
             and ratio(debit.amount_centimes, credit.amount_centimes) >= spec.share_bps]
    match = max(pairs, key=lambda p: (min(p[0].amount_centimes, p[1].amount_centimes), p[0].transaction_id, p[1].transaction_id), default=None)
    hit = (match is not None and match[2] >= spec.share_bps and factor >= spec.ratio_bps
           and len(current.monetary) >= spec.min_observed)
    return result(rule, spec, ctx, triggered=hit, method="gross outgoing rate and temporal credit/debit proximity",
                  observed={"inflow_centimes": current.inflow, "outflow_centimes": current.outflow,
                            "outflow_rate_ratio_bps": factor, "own_transfers_excluded": len(current.own_ids),
                            "paired_amount_ratio_bps": match[2] if match else 0},
                  baseline={"outgoing_centimes": past.outflow, "days": ctx.baseline_days},
                  reason=(f"Outgoing activity totalled {current.outflow} centimes. A preceding credit and nearby debit met the configured proximity comparison."
                          if match else "No qualifying credit and debit pair was found."),
                  transactions=match[:2] if match else (), historical=past.outgoing, anchor=match[0] if match else None,
                  strength=factor, limitations=["Temporal proximity does not identify or trace specific funds."])


def channel_change(ctx, spec):
    rule, past, current = "R06", ctx.past, ctx.current
    p, n = len(past.completed), len(current.completed)
    if not eligible(ctx, spec, p) or n < spec.min_observed:
        return insufficient(rule, spec, ctx, p)
    keys = sorted(current.channels.keys() | past.channels.keys())
    distance = sum(abs(current.channels[k] * p - past.channels[k] * n) for k in keys) * 5000 // (p * n)
    increasing = {k for k in keys if current.channels[k] * p > past.channels[k] * n}
    tx = [t for t in current.completed if t.payment_channel in increasing]
    unsupported = sorted(set(current.channels) - ctx.account.supported_channels)
    return result(rule, spec, ctx, triggered=bool(tx) and distance >= spec.share_bps,
                  method="total variation of completed channel shares",
                  observed={"channels": dict(current.channels), "variation_bps": distance,
                            "unsupported_channels": unsupported, "authorized_channels": sorted(ctx.account.supported_channels)},
                  baseline={"channels": dict(past.channels)},
                  reason=f"Completed payment channel shares shifted by {distance} basis points; increased channels were {', '.join(sorted(increasing))}.",
                  transactions=tx, historical=past.completed, anchor=largest(tx), strength=2 * distance)


def payment_failures(ctx, spec):
    rule, past, current = "R07", ctx.past, ctx.current
    if not eligible(ctx, spec, len(past.rows)):
        return insufficient(rule, spec, ctx, len(past.rows))
    share = ratio(current.unsuccessful, len(current.rows))
    historic = ratio(past.unsuccessful, len(past.rows))
    factor = ratio(share, historic)
    tx = [t for t in current.rows if t.transaction_status != "completed"]
    hit = len(tx) >= spec.min_observed and share >= spec.share_bps and factor >= spec.ratio_bps
    critical = hit and spec.critical_count > 0 and len(tx) >= spec.critical_count and share >= spec.critical_share_bps
    return result(rule, spec, ctx, triggered=hit, method="unsuccessful attempt count and share vs baseline share",
                  observed={"failed": current.statuses["failed"], "rejected": current.statuses["rejected"], "share_bps": share},
                  baseline={"failed": past.statuses["failed"], "rejected": past.statuses["rejected"], "share_bps": historic},
                  reason=f"{len(tx)} unsuccessful attempts made up {share} basis points of recent attempts versus {historic} previously.",
                  transactions=tx, historical=past.rows, anchor=tx[-1] if tx else None, strength=share * 2,
                  critical=critical, limitations=["Unsuccessful attempts contributed zero to completed monetary totals."])


def business_activity(ctx, spec):
    rule, past, current = "R10", ctx.past, ctx.current
    if not ctx.account.business:
        return result(rule, spec, ctx, availability="not_applicable", method="business eligibility", reason="Account is outside this business cohort.")
    historical = [t for t in past.incoming if t.merchant_id or t.transaction_type == "Business revenue"]
    observed = [t for t in current.incoming if t.merchant_id or t.transaction_type == "Business revenue"]
    if not eligible(ctx, spec, len(historical)):
        return insufficient(rule, spec, ctx, len(historical))
    old, new = (sum(t.amount_centimes for t in rows) for rows in (historical, observed))
    factor = normalized_total(new, old, ctx)
    return result(rule, spec, ctx, triggered=len(observed) >= spec.min_observed and new >= spec.min_amount_centimes
                  and factor >= spec.ratio_bps, method="business settlement daily rate ratio",
                  observed={"receipts_centimes": new, "receipts": len(observed), "rate_ratio_bps": factor},
                  baseline={"receipts_centimes": old, "receipts": len(historical), "days": ctx.baseline_days},
                  reason=f"Business receipts totalled {new} centimes over {ctx.observed_days} days versus {old} over the earlier {ctx.baseline_days} days.",
                  transactions=observed, historical=historical, anchor=largest(observed), strength=factor)
