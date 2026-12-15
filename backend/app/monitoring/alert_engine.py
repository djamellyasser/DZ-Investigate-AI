from collections import Counter, defaultdict
from time import perf_counter

from app.monitoring.config import local
from app.monitoring.deduplication import alerts_from, select
from app.monitoring.feature_extractor import group_movements
from app.monitoring.historical_baseline import comparison, segments
from app.monitoring.rule_engine import CUSTOMER_RULES, RULES


def run(repository, cfg):
    start_timer = perf_counter()
    release = repository.release()
    start, end = local(cfg.monitoring.observation_start), local(cfg.monitoring.observation_end_exclusive)
    coverage = local(release["first_day"])
    if start < coverage or end.date() > release["end_exclusive"]:
        raise ValueError("Monitoring dates are outside the imported ledger coverage")

    windows = list(segments(cfg.monitoring))
    accounts = repository.accounts(end)
    owners = {a.account_id: a.customer_id for a in accounts}
    movements = repository.movements(coverage, end)
    transaction_lookup = {t.transaction_id: t for t in movements}
    account_rows, customer_rows = group_movements(movements, owners)
    complaints = repository.complaints(start, end)
    customer_accounts = defaultdict(list)
    for account in accounts:
        customer_accounts[account.customer_id].append(account)
    contextual = any(cfg.rules[key].enabled for key in CUSTOMER_RULES)
    contexts = [repository.context(window) if contextual else {} for window in windows]
    extraction = perf_counter() - start_timer
    rule_counts = defaultdict(Counter)
    rule_seconds = defaultdict(float)
    baseline_seconds = 0.0
    hits = []
    evaluated_accounts = set()

    for window, by_customer in zip(windows, contexts, strict=True):
        for account in accounts:
            if local(account.opening_date) >= window.end:
                continue
            evaluated_accounts.add(account.account_id)
            cases = tuple(c for c in complaints[account.account_id]
                          if window.start.date().isoformat() <= c["submission_date"] < window.end.date().isoformat())
            start_comparison = perf_counter()
            ctx = comparison(account, {account.account_id}, "account", account_rows[account.account_id], owners,
                             window, cfg.monitoring, coverage, complaints=cases,
                             complaints_transactions=transaction_lookup)
            baseline_seconds += perf_counter() - start_comparison
            evaluate(ctx, cfg, False, hits, rule_counts, rule_seconds)
        for customer, owned in customer_accounts.items():
            if not contextual:
                break
            opened = [a for a in owned if local(a.opening_date) < window.end]
            if not opened:
                continue
            first = min(opened, key=lambda a: (a.opening_date, a.account_id))
            kyc, financial = by_customer.get(customer, (None, None))
            start_comparison = perf_counter()
            ctx = comparison(first, {a.account_id for a in opened}, "customer", customer_rows[customer], owners,
                             window, cfg.monitoring, coverage, kyc=kyc, financial=financial)
            baseline_seconds += perf_counter() - start_comparison
            evaluate(ctx, cfg, True, hits, rule_counts, rule_seconds)

    grouped = alerts_from(hits, cfg.output.deduplication_enabled)
    selected = select(grouped, cfg.output.target_alert_count, cfg.output.rule_coverage_first)
    stats = {
        "monitored_accounts": len(evaluated_accounts),
        "monitored_customers": len({owners[a] for a in evaluated_accounts}),
        "monitored_transactions": sum(start <= t.timestamp < end for t in movements),
        "loaded_history_transactions": sum(t.timestamp < start for t in movements),
        "windows": len(windows),
        "candidate_count": len(hits), "grouped_count": len(grouped), "deduplicated_count": len(hits) - len(grouped),
        "selected_count": len(selected), "unselected_count": len(grouped) - len(selected),
        "rule_coverage": {rule: dict(counts) for rule, counts in sorted(rule_counts.items())},
        "timing_seconds": {"extraction": extraction, "baseline_and_features": baseline_seconds,
                           "rules": dict(sorted(rule_seconds.items())), "engine": perf_counter() - start_timer},
    }
    return release["release_sha256"], selected, stats, {t.transaction_id: t.timestamp for t in movements}


def evaluate(ctx, cfg, customer_scope, hits, counts, seconds):
    for rule, function in RULES.items():
        spec = cfg.rules[rule]
        if not spec.enabled or (rule in CUSTOMER_RULES) != customer_scope:
            continue
        start = perf_counter()
        result = function(ctx, spec)
        seconds[rule] += perf_counter() - start
        counts[rule]["evaluated"] += 1
        counts[rule][result.data_availability] += 1
        if result.triggered:
            if not result.anchor_id or not result.supporting_transaction_ids:
                raise ValueError(f"{rule} triggered without an anchor and supporting transactions")
            hits.append(result)
            counts[rule]["triggered"] += 1
