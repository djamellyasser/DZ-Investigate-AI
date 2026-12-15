from collections import Counter, defaultdict
from datetime import timedelta

import pandas as pd

from app.data_pipeline.enrichment.kyc_generator import profile_at
from app.data_pipeline.enrichment.provenance import CALCULATED

INCOME = {"Salary payment", "Income payment", "Business revenue"}


def centime_mean(values):
    return (2 * sum(values) + len(values)) // (2 * len(values)) if values else 0


def centime_median(values):
    ordered = sorted(values)
    n = len(ordered)
    return centime_mean(ordered[(n - 1) // 2:n // 2 + 1]) if n else 0


def windows(start, end, monthly):
    if not monthly:
        return [(start, end)]
    edges = pd.date_range(start.replace(day=1), end, freq="MS")
    return [(max(start, edge.date()), min(end, (edge + pd.offsets.MonthEnd()).date()))
            for edge in edges]


def monthly_totals(values, count):
    return (2 * sum(values) + count) // (2 * count) if count else 0


def generate(inputs, config, kyc_profiles, start, end=None):
    profiles = defaultdict(list)
    for row in kyc_profiles:
        profiles[row["customer_id"]].append(row)
    periods = windows(start, end or config.as_of_date, config.financial_profiles.generate_monthly_snapshots)
    merchant_categories = {mid: m["merchant_category"] for mid, m in inputs.merchants.items()}
    output = []
    for cid, accounts in inputs.accounts_by_customer.items():
        own = {a["account_id"] for a in accounts}
        opening = min(a["opening_date"] for a in accounts)
        all_tx = inputs.transactions_by_customer[cid]
        for period_start, period_end in periods:
            declared = profile_at(profiles[cid], period_end)
            coverage = max(period_start, opening)
            days = max(0, (period_end - coverage).days + 1)
            months = (period_end.year - coverage.year) * 12 + period_end.month - coverage.month + 1 if days else 0
            period = [tx for tx in all_tx if period_start <= tx["timestamp"].date() <= period_end]
            history = [tx for tx in all_tx if start <= tx["timestamp"].date() <= period_end
                       and tx["transaction_status"] == "completed"]
            attempts = Counter(tx["transaction_status"] for tx in period)
            completed = [tx for tx in period if tx["transaction_status"] == "completed"]
            channels, categories, counterparties = Counter(), Counter(), Counter()
            inbound, outbound, amount_list = [], [], []
            own_ids = []
            salary_count, business = 0, False
            for tx in completed:
                sender, receiver = tx["sender_account_id"], tx["receiver_account_id"]
                amount, purpose = tx["amount_dzd"], tx["transaction_type"]
                channels[tx["payment_channel"]] += 1
                if sender in own and receiver in own:
                    own_ids.append(tx["transaction_id"])
                    continue
                amount_list.append(amount)
                if receiver in own:
                    inbound.append(amount)
                    if sender:
                        counterparties[sender] += 1
                    salary_count += purpose == "Salary payment"
                else:
                    outbound.append(amount)
                    if receiver:
                        counterparties[receiver] += 1
                    if tx["merchant_id"]:
                        categories[merchant_categories[tx["merchant_id"]]] += amount
                business |= purpose in {"Business revenue", "Business operating expense"} or (
                    receiver in own and tx["merchant_id"] is not None
                )

            income_history, peer_history = defaultdict(list), defaultdict(list)
            for tx in history:
                sender, receiver = tx["sender_account_id"], tx["receiver_account_id"]
                if (sender in own) == (receiver in own):
                    continue
                if receiver in own and tx["transaction_type"] in INCOME:
                    income_history[tx["transaction_type"]].append(tx)
                peer = sender if receiver in own else receiver
                if peer:
                    peer_history[peer].append(tx)
            repeated_income = {key: seq for key, seq in income_history.items()
                               if len({(t["timestamp"].year, t["timestamp"].month) for t in seq}) >= 2}
            repeated_peers = {key: seq for key, seq in peer_history.items() if len(seq) >= 2}
            evidence_ids = {t["transaction_id"] for seq in (*repeated_income.values(), *repeated_peers.values()) for t in seq}
            output.append(dict(
                financial_profile_id=f"DZ-FIN-{cid.rsplit('-', 1)[-1]}-{period_end:%Y%m%d}", customer_id=cid,
                profile_period_start=period_start, profile_period_end=period_end, available_from=period_end + timedelta(days=1),
                declared_kyc_id=declared["kyc_id"] if declared else None,
                declared_monthly_income_centimes=declared["declared_monthly_income_centimes"] if declared else None,
                observed_average_monthly_inflow_centimes=monthly_totals(inbound, months),
                observed_average_monthly_outflow_centimes=monthly_totals(outbound, months),
                observed_average_transaction_amount_centimes=centime_mean(amount_list),
                median_transaction_amount_centimes=centime_median(amount_list),
                monthly_transaction_count=monthly_totals([len(period)], months),
                completed_transaction_count=attempts["completed"], rejected_transaction_count=attempts["rejected"],
                failed_transaction_count=attempts["failed"],
                frequently_used_payment_channels=ranked(channels), recurring_income_sources=sorted(repeated_income),
                recurring_counterparties=sorted(repeated_peers), main_spending_categories=ranked(categories),
                unique_counterparty_count=len(counterparties), observed_salary_frequency=salary_count,
                observed_business_activity=business, coverage_days=days, eligible_calendar_months=months,
                history_status="unobserved" if not days else "partial" if coverage > period_start or
                (not period) else "observed",
                own_account_transfer_count=len(own_ids), own_account_transfer_ids=own_ids,
                source_transaction_ids=[tx["transaction_id"] for tx in period],
                recurrence_transaction_ids=sorted(evidence_ids), source=CALCULATED,
            ))
    return output


def ranked(counts, maximum=5):
    return sorted(counts, key=lambda key: (-counts[key], key))[:maximum]
