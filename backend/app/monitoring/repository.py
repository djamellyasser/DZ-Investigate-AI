from collections import defaultdict
from datetime import timedelta

from sqlalchemy import text

from app.monitoring.feature_extractor import Account, Movement


class MonitoringRepository:
    def __init__(self, connection):
        self.connection = connection

    def release(self):
        row = self.connection.execute(text("SELECT * FROM monitoring_read.release_info()")).mappings().one()
        if row["first_day"] is None or row["end_exclusive"] is None:
            raise ValueError("The operational monitoring ledger is empty")
        return row

    def accounts(self, end):
        rows = self.connection.execute(text("SELECT * FROM monitoring_read.accounts_at(:end)"), {"end": end}).mappings()
        return [Account(r["account_id"], r["customer_id"], r["opening_date"], r["business"], frozenset(r["channels"])) for r in rows]

    def movements(self, start, end):
        rows = self.connection.execute(text("SELECT * FROM monitoring_read.transactions_between(:start,:end)"),
                                       {"start": start, "end": end}).mappings()
        return [Movement(**row) for row in rows]

    def context(self, window):
        as_of = window.end - timedelta(microseconds=1)
        rows = self.connection.execute(text("SELECT * FROM monitoring_read.context_at(:as_of)"),
                                       {"as_of": as_of}).mappings()
        return {r["customer_id"]: (r["kyc"], r["financial"]) for r in rows}

    def complaints(self, start, end):
        rows = self.connection.execute(text("SELECT * FROM monitoring_read.complaints_between(:start,:end)"),
                                       {"start": start.date(), "end": end.date()}).mappings()
        indexed = defaultdict(list)
        for r in rows:
            item = dict(r)
            item["submission_date"] = r["submission_date"].isoformat()
            indexed[r["account_id"]].append(item)
        return indexed

    def ledger(self):
        return self.connection.execute(text("SELECT monitoring_read.ledger_identity()")).scalar_one()

    def validate(self, run_id):
        return self.connection.execute(text("SELECT monitoring_read.validate_run(:run_id)"), {"run_id": run_id}).scalar_one()
