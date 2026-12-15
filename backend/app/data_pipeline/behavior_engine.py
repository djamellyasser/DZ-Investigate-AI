from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.data_pipeline.domain import LOCAL_ZONE, OPTIONAL_ROUTES, ROUTES, UTILITY_CATEGORIES, supports_account


@dataclass(frozen=True)
class Event:
    timestamp: datetime
    account: str
    route: str | None = None
    case: int | None = None


def window(config):
    start = datetime.combine(config.history_start, time(), ZoneInfo(LOCAL_ZONE))
    return start, (pd.Timestamp(start) + pd.DateOffset(months=config.history_months)).to_pydatetime()


class Behavior:
    def __init__(self, config, customers, accounts, institutions, merchants, rng):
        self.config, self.rng = config, rng
        self.customers = {c["customer_id"]: c for c in customers}
        self.accounts = {a["account_id"]: a for a in accounts}
        self.banks = {b["institution_id"]: b for b in institutions}
        self.primary = list(self.accounts)[:len(customers)]
        self.primary_set = set(self.primary)
        self.monthly_factors = {}
        self.merchants = {m["merchant_id"]: m for m in merchants}
        self.contacts = {}
        self.shops = {}
        self.options = {}
        self.bill_dzd = {}
        self.payday = {}
        self.bill_day = {}
        self.operating_day = {}
        for aid, account in self.accounts.items():
            customer = self.customers[account["customer_id"]]
            others = [x for x in self.primary if self.accounts[x]["customer_id"] != account["customer_id"]]
            nearby = [x for x in others if self.customer(x)["wilaya"] == customer["wilaya"]]
            self.contacts[aid] = self.sample(nearby, 3) + self.sample(others, 3)
            self.bill_dzd[aid] = round(config.amount_anchors_dzd["bill"] * rng.uniform(0.65, 1.5)) * 100
            self.payday[aid] = int(rng.integers(1, 6))
            self.bill_day[aid] = int(rng.integers(8, 20))
            self.operating_day[aid] = int(rng.integers(13, 23))
            for name in ("tpe", "internet", "qr", "bill"):
                route = ROUTES[name]
                eligible = [m for m in merchants if m["account_id"] != aid
                            and route.channel in m["supported_payment_channels"]
                            and (name != "bill" or m["merchant_category"] in UTILITY_CATEGORIES)]
                local = [m for m in eligible if m["wilaya"] == customer["wilaya"]]
                if name == "bill":
                    self.shops[aid, name] = self.sample(local or eligible, 1)
                else:
                    self.shops[aid, name] = self.sample(local, 4) + self.sample(eligible, 3)
            self.options[aid] = [name for name in OPTIONAL_ROUTES if self.feasible(aid, name)]
        self.weights = {}
        for aid, options in self.options.items():
            values = np.array([config.route_weights[name] for name in options])
            self.weights[aid] = values / values.sum()

    def sample(self, rows, count):
        if not rows:
            return []
        return [rows[i] for i in self.rng.choice(len(rows), min(count, len(rows)), replace=False)]

    def customer(self, aid):
        return self.customers[self.accounts[aid]["customer_id"]]

    def institution(self, aid):
        return self.banks[self.accounts[aid]["institution_id"]]

    def supports(self, aid, channel):
        return (supports_account(self.accounts[aid]["account_type"], channel)
                and channel in self.institution(aid)["supported_payment_channels"])

    def feasible(self, aid, name):
        route = ROUTES[name]
        if not self.supports(aid, route.channel):
            return False
        if route.topology in {"merchant", "bill"}:
            return bool(self.shops[aid, name])
        if route.topology == "internal":
            return any(self.supports(target, route.channel) for target in self.contacts[aid])
        return True

    def target(self, aid, name):
        route = ROUTES[name]
        if route.topology == "incoming":
            return None, aid, None
        if route.topology == "outgoing":
            return aid, None, None
        if route.topology == "internal":
            target = [x for x in self.contacts[aid] if self.supports(x, route.channel)]
            return aid, str(self.rng.choice(target)), None
        shops = self.shops[aid, name]
        merchant = shops[int(self.rng.integers(len(shops)))]
        return aid, merchant["account_id"], merchant["merchant_id"]

    def plan(self, cases):
        start, end = window(self.config)
        days = (end - start).days
        for case in cases:
            aid = self.primary[int(self.rng.integers(len(self.primary)))]
            date = start + timedelta(days=int(self.rng.integers(days)), hours=11)
            yield Event(date, aid, "cash", case["index"])

        remaining = self.config.transactions - len(cases)
        months = pd.date_range(start.replace(day=1), end, freq="MS", inclusive="left")
        # Include each customer before adding discretionary events when the configured count permits.
        for recurring in ("income", "bill", "operating"):
            for month in months:
                for aid in self.primary:
                    if not remaining:
                        return
                    customer = self.customer(aid)
                    business = self.config.segments[customer["customer_type"]].business
                    if recurring == "income":
                        name = "business_revenue" if business else "salary" if customer["employment_status"] == "employed" else "income"
                        day = min(month.days_in_month, self.payday[aid])
                    elif recurring == "bill" and self.feasible(aid, "bill"):
                        name, day = "bill", self.bill_day[aid]
                    elif recurring == "operating" and business:
                        name, day = "operating", self.operating_day[aid]
                    else:
                        continue
                    date = month.replace(day=day, hour=9).to_pydatetime()
                    if start <= date < end:
                        yield Event(date, aid, name)
                        remaining -= 1

        account_ids = list(self.accounts)
        activity = np.array([self.config.segments[self.customer(a)["customer_type"]].activity
                             * (1 if a in self.primary_set else 0.22) for a in account_ids])
        dates = [start + timedelta(days=i) for i in range(days)]
        daily = np.array([self.config.seasonal_spending.get(d.month, 1) *
                          (0.86 if d.weekday() in (4, 5) else 1) for d in dates])
        for a, day, second in zip(self.rng.choice(len(account_ids), remaining, p=activity / activity.sum()),
                                  self.rng.choice(days, remaining, p=daily / daily.sum()),
                                  self.rng.integers(8 * 3600, 22 * 3600, size=remaining), strict=True):
            yield Event(dates[day] + timedelta(seconds=int(second)), account_ids[a])

    def amount(self, event, name, case, merchant_id):
        income = self.customer(event.account)["monthly_income_dzd"]
        key = (event.account, event.timestamp.year, event.timestamp.month)
        if key not in self.monthly_factors:
            variation = self.config.monthly_variation
            self.monthly_factors[key] = self.rng.uniform(1 - variation, 1 + variation)
        month_factor = self.monthly_factors[key]
        season = self.config.seasonal_spending.get(event.timestamp.month, 1)
        if case and case["kind"] in {"legitimate_unusual", "potentially_suspicious"}:
            return max(100, round(income * self.rng.uniform(2.8, 4.5)))
        if name in {"salary", "income", "business_revenue"}:
            return max(100, round(income * (month_factor if name == "business_revenue" else 1)))
        if name == "operating":
            return max(100, round(income * 0.34 * month_factor))
        if name == "bill":
            return max(100, round(self.bill_dzd[event.account] * month_factor))
        anchor = self.config.amount_anchors_dzd[name] * 100
        if merchant_id is not None:
            category = self.merchants[merchant_id]["merchant_category"]
            anchor *= self.config.merchant_spend_factors[category]
        # Cap the income effect so income shapes spending without imposing identical histories.
        income_scale = min(2.2, max(0.4, (income / 5_500_000) ** 0.45))
        amount = anchor * income_scale * month_factor * season * self.rng.lognormal(-0.18, 0.6)
        if name == "atm":
            return max(100_000, round(amount / 100_000) * 100_000)
        return max(100, round(amount))
