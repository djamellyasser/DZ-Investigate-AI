from datetime import date, timedelta

import pytest

from app.monitoring.config import Rule, load_config, local
from app.monitoring.deduplication import alerts_from, select
from app.monitoring.feature_extractor import Account, Movement, group_movements, summarize
from app.monitoring.historical_baseline import comparison, segments
from app.monitoring.rule_engine import RULES
from app.monitoring.schemas import Period

STAMP = local(date(2025, 6, 1))
ACCOUNT = Account("A", "C", date(2024, 1, 1), False, frozenset({"TPE", "Internet", "Bank transfer", "Branch"}))
OWNERS = {"A": "C", "B": "C", "X": "OTHER", "Y": "OTHER", "Z": "THIRD"}
SPEC = Rule(min_samples=1, min_observed=1, min_amount_centimes=100, ratio_bps=15000, share_bps=2000)


def tx(tid, when, src, dest, amount, status="completed", channel="TPE", purpose="Bank transfer", merchant=None):
    return Movement(tid, when, src, dest, amount, status, channel, purpose, merchant)


@pytest.fixture
def context():
    period = load_config().monitoring.model_copy(update={"baseline_days": 151, "min_baseline_days": 1})
    past = [
        tx("old1", STAMP - timedelta(days=70), None, "A", 500, purpose="Salary payment"),
        tx("old2", STAMP - timedelta(days=40), None, "A", 500, purpose="Salary payment"),
        tx("old3", STAMP - timedelta(days=10), "A", "X", 100),
        tx("old4", STAMP - timedelta(days=5), "A", "X", 100),
        tx("old-business", STAMP - timedelta(days=3), "X", "A", 100, merchant="M"),
    ]
    recent = [
        tx("in", STAMP + timedelta(hours=1), None, "A", 6000, channel="Branch", purpose="Business revenue"),
        tx("merchant", STAMP + timedelta(hours=2), "Y", "A", 5500, channel="Internet", merchant="M"),
        tx("out", STAMP + timedelta(hours=3), "A", "Z", 5000, channel="Internet"),
        tx("own", STAMP + timedelta(hours=4), "A", "B", 99999, channel="Bank transfer"),
        tx("bad", STAMP + timedelta(hours=5), "A", "Z", 99999, status="failed"),
        tx("rejected", STAMP + timedelta(hours=6), "A", "Z", 99999, status="rejected"),
        tx("future", STAMP + timedelta(days=5), "X", "A", 99999999),
    ]
    return comparison(
        ACCOUNT, {"A", "B"}, "customer", past + recent, OWNERS,
        Period(start=STAMP, end=STAMP + timedelta(days=5)), period, local(date(2025, 1, 1)),
        kyc={"kyc_id": "KYC", "declared_monthly_income_centimes": 1000, "expected_transaction_count": 2,
             "verification_status": "verified", "expected_payment_channels": ["TPE"]},
        complaints=({"complaint_id": "CMP", "complaint_type": "Disputed transaction",
                     "transaction_id": "out", "submission_date": "2025-06-01"},),
        complaints_transactions={t.transaction_id: t for t in recent},
    )


@pytest.mark.parametrize("rule", sorted(RULES))
def test_each_rule_has_calculated_evidence(rule, context):
    from dataclasses import replace
    ctx = context
    if rule == "R10":
        ctx = replace(ctx, account=replace(ACCOUNT, business=True), entity="account")
    result = RULES[rule](ctx, SPEC)
    assert result.triggered, result
    assert result.baseline_period.end <= result.observation_period.start
    assert result.trigger_reason and result.supporting_transaction_ids and result.supporting_record_references
    assert "future" not in result.supporting_transaction_ids
    assert "own" not in result.supporting_transaction_ids or rule in {"R02", "R06"}


def test_segregates_amounts_and_counts(context):
    f = context.current
    assert f.inflow == 11500 and f.outflow == 5000
    assert f.statuses == {"completed": 4, "failed": 1, "rejected": 1}
    assert f.amounts == [5000, 5500, 6000] and f.median == f.mean == 5500 and f.mad == 500
    assert f.own_ids == ["own"] and f.stddev == 408 and f.max_amount == 6000
    accounts, customers = group_movements(f.rows, OWNERS)
    assert len(customers["C"]) == 6 and len(accounts["B"]) == 1
    assert summarize(accounts["B"], {"B"}, OWNERS).inflow == 0


def test_insufficient_and_missing_kyc(context):
    from dataclasses import replace
    inadequate = replace(context, baseline_days=0, kyc=None)
    assert RULES["R01"](inadequate, SPEC).data_availability == "insufficient_data"
    assert RULES["R08"](inadequate, SPEC).data_availability == "missing_information"
    assert RULES["R09"](inadequate, SPEC).triggered


def test_priority_and_batched_event_grouping(context):
    amount = RULES["R01"](context, SPEC)
    spike = RULES["R02"](context, SPEC)
    movement = RULES["R05"](context, SPEC)
    batch = alerts_from([movement, spike, amount], True)
    assert len(batch) == 1 and batch[0].priority == "MEDIUM"
    assert len({h.family for h in batch[0].hits}) == 2
    assert batch == alerts_from([amount, spike, movement], True)
    assert batch == select(batch, 1, True)
    failures = RULES["R07"](context, SPEC.model_copy(update={"critical_count": 2, "critical_share_bps": 3000}))
    assert failures.technical_priority == "CRITICAL"
    assert alerts_from([amount], True)[0].priority != "CRITICAL"


def test_default_config_and_whole_release_windows():
    cfg = load_config()
    assert len(cfg.digest) == 64 and len(cfg.rules) == 10
    windows = list(segments(cfg.monitoring))
    assert len(windows) == 6 and windows[0].start == STAMP and windows[-1].end.date() == date(2025, 7, 1)
    assert all(a.end == b.start for a, b in zip(windows, windows[1:]))
