from bisect import bisect_left
from dataclasses import dataclass
from datetime import timedelta

from app.monitoring.config import local
from app.monitoring.feature_extractor import Account, Features, summarize
from app.monitoring.schemas import Period


@dataclass
class Context:
    account: Account
    accounts: set[str]
    entity: str
    owners: dict[str, str]
    observation: Period
    baseline: Period
    current: Features
    past: Features
    observed_days: int
    baseline_days: int
    min_baseline_days: int
    kyc: dict | None = None
    financial: dict | None = None
    complaints: tuple = ()
    complaints_transactions: dict | None = None

    def anchor_account(self, tx):
        if self.entity == "account":
            return self.account.account_id
        return next((a for a in (tx.receiver_account_id, tx.sender_account_id) if a in self.accounts), self.account.account_id)


def segments(period):
    cursor = local(period.observation_start)
    stop = local(period.observation_end_exclusive)
    while cursor < stop:
        end = min(cursor + timedelta(days=period.observation_days), stop)
        yield Period(start=cursor, end=end)
        cursor = end


def comparison(account, accounts, entity, rows, owners, observation, cfg, coverage_start, **context):
    eligible = max(coverage_start, local(account.opening_date))
    baseline_start = max(observation.start - timedelta(days=cfg.baseline_days), eligible)
    # Empty baseline on a new account is represented by equal bounds.
    baseline_start = min(baseline_start, observation.start)
    index = [t.timestamp for t in rows]
    first, pivot, last = (bisect_left(index, stamp) for stamp in (baseline_start, observation.start, observation.end))
    return Context(account, accounts, entity, owners, observation, Period(start=baseline_start, end=observation.start),
                   summarize(rows[pivot:last], accounts, owners), summarize(rows[first:pivot], accounts, owners),
                   max(0, (observation.end - max(observation.start, eligible)).days),
                   (observation.start - baseline_start).days, cfg.min_baseline_days, **context)
