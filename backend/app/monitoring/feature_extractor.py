from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from math import isqrt

from app.monitoring.config import ZONE

INCOME_TYPES = {"Salary payment", "Income payment", "Business revenue"}


@dataclass(frozen=True)
class Movement:
    transaction_id: str
    timestamp: datetime
    sender_account_id: str | None
    receiver_account_id: str | None
    amount_centimes: int
    transaction_status: str
    payment_channel: str
    transaction_type: str
    merchant_id: str | None = None


def percentile(sorted_amounts, pct):
    return sorted_amounts[max(0, (pct * len(sorted_amounts) + 99) // 100 - 1)] if sorted_amounts else 0


def median_int(amounts):
    if not amounts:
        return 0
    middle = len(amounts) // 2
    return (amounts[middle] + amounts[(len(amounts) - 1) // 2] + 1) // 2


def divide(amount, denominator):
    return amount // denominator if denominator else 0


@dataclass
class Features:
    rows: list[Movement]
    completed: list[Movement]
    monetary: list[Movement]
    incoming: list[Movement]
    outgoing: list[Movement]
    external_income: list[Movement]
    external_funding: list[Movement]
    counterparty_rows: dict[str, list[Movement]]
    channels: Counter
    statuses: Counter
    recurring_types: Counter
    own_ids: list[str]
    amounts: list[int]
    inflow: int
    outflow: int
    mean: int
    median: int
    stddev: int
    mad: int
    max_amount: int
    income_months: int

    @property
    def unsuccessful(self):
        return self.statuses["failed"] + self.statuses["rejected"]


def summarize(rows, accounts: set[str], owners: dict[str, str]):
    completed, monetary, incoming, outgoing, income, funding, own_ids = [], [], [], [], [], [], []
    counterparties = defaultdict(list)
    channels, statuses, recurring = Counter(), Counter(), Counter()
    for tx in rows:
        statuses[tx.transaction_status] += 1
        if tx.transaction_status != "completed":
            continue
        completed.append(tx)
        channels[tx.payment_channel] += 1
        sender, receiver = tx.sender_account_id, tx.receiver_account_id
        same_customer = sender is not None and receiver is not None and owners[sender] == owners[receiver]
        if same_customer:
            own_ids.append(tx.transaction_id)
            continue
        monetary.append(tx)
        if receiver in accounts:
            incoming.append(tx)
            peer = sender
            if sender is None:
                funding.append(tx)
                if tx.transaction_type in INCOME_TYPES:
                    income.append(tx)
                    recurring[tx.transaction_type] += 1
        else:
            outgoing.append(tx)
            peer = receiver
        if peer is not None:
            counterparties[peer].append(tx)
    amounts = sorted(row.amount_centimes for row in monetary)
    size, total = len(amounts), sum(amounts)
    middle = median_int(amounts)
    variance = divide(size * sum(x * x for x in amounts) - total * total, size * size)
    return Features(rows, completed, monetary, incoming, outgoing, income, funding, dict(counterparties), channels,
                    statuses, recurring, own_ids, amounts, sum(t.amount_centimes for t in incoming),
                    sum(t.amount_centimes for t in outgoing), divide(total, size), middle, isqrt(variance),
                    median_int(sorted(abs(x - middle) for x in amounts)), amounts[-1] if amounts else 0,
                    len({t.timestamp.astimezone(ZONE).strftime("%Y-%m") for t in income}))


@dataclass(frozen=True)
class Account:
    account_id: str
    customer_id: str
    opening_date: date
    business: bool
    supported_channels: frozenset[str]


def group_movements(movements, owners):
    account_rows, customer_rows = defaultdict(list), defaultdict(list)
    for tx in movements:
        participants = sorted({x for x in (tx.sender_account_id, tx.receiver_account_id) if x})
        for aid in participants:
            account_rows[aid].append(tx)
        for cid in sorted({owners[aid] for aid in participants}):
            customer_rows[cid].append(tx)
    return account_rows, customer_rows
