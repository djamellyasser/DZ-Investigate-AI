from datetime import datetime
from typing import Literal, Sequence

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

STATUSES = {"completed", "rejected", "failed"}

CUSTOMER = text("SELECT * FROM banking_read.customer_at(:customer, :as_of)")
ACCOUNTS = text("SELECT * FROM banking_read.accounts_at(:customer, :as_of)")
ACCOUNT = text("SELECT * FROM banking_read.account_at(:account, :as_of)")
TRANSACTIONS = text("""
    SELECT * FROM banking_read.transactions_at(:account, :start_at, :as_of, :direction, CAST(:statuses AS text[]), :row_limit)
""")
KYC = text("SELECT * FROM banking_read.kyc_at(:customer, :as_of)")
DOCUMENTS = text("SELECT * FROM banking_read.documents_at(:customer, :as_of)")
FINANCIAL = text("SELECT * FROM banking_read.financial_at(:customer, :as_of)")
COMPLAINTS = text("SELECT * FROM banking_read.complaints_at(:customer, :as_of)")
COUNTERPARTIES = text("SELECT * FROM banking_read.counterparties_at(:account, :start_at, :as_of)")
TOTALS = text("SELECT * FROM banking_read.totals_at(:account, :start_at, :as_of)")


def cutoff(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Historical reads require an explicit timezone-aware timestamp")
    return value


class BankingRepository:
    """Internal reads over approved SQL functions with explicit local-time cutoffs."""

    def __init__(self, session: Connection | Session):
        self.session = session

    def customer(self, customer_id: str, *, as_of: datetime):
        return self.session.execute(CUSTOMER, {"customer": customer_id, "as_of": cutoff(as_of)}).mappings().one_or_none()

    def accounts(self, customer_id: str, *, as_of: datetime):
        return self._customer_read(ACCOUNTS, customer_id, as_of).all()

    def account(self, account_id: str, *, as_of: datetime):
        return self.session.execute(ACCOUNT, {"account": account_id, "as_of": cutoff(as_of)}).scalar_one_or_none()

    def transactions(self, account_id: str, *, start_at: datetime, as_of: datetime,
                     direction: Literal["incoming", "outgoing", "both"] = "both",
                     statuses: Sequence[str] | None = None, limit: int = 100):
        if direction not in {"incoming", "outgoing", "both"} or not 1 <= limit <= 10000:
            raise ValueError("Invalid transaction direction or limit")
        if statuses is not None and not set(statuses) <= STATUSES:
            raise ValueError("Invalid transaction status")
        params = self._range(account_id, start_at, as_of)
        params.update(direction=direction, statuses=list(statuses) if statuses is not None else None, row_limit=limit)
        return self.session.execute(TRANSACTIONS, params).mappings().all()

    def kyc(self, customer_id: str, *, as_of: datetime):
        return self._customer_read(KYC, customer_id, as_of).one_or_none()

    def documents(self, customer_id: str, *, as_of: datetime):
        return self._customer_read(DOCUMENTS, customer_id, as_of).all()

    def financial_profiles(self, customer_id: str, *, as_of: datetime):
        return self._customer_read(FINANCIAL, customer_id, as_of).all()

    def complaints(self, customer_id: str, *, as_of: datetime):
        return self._customer_read(COMPLAINTS, customer_id, as_of).all()

    def counterparties(self, account_id: str, *, start_at: datetime, as_of: datetime):
        return self.session.execute(COUNTERPARTIES, self._range(account_id, start_at, as_of)).mappings().all()

    def totals(self, account_id: str, *, start_at: datetime, as_of: datetime):
        return self.session.execute(TOTALS, self._range(account_id, start_at, as_of)).mappings().all()

    def _customer_read(self, query, customer_id, as_of):
        return self.session.execute(query, {"customer": customer_id, "as_of": cutoff(as_of)}).scalars()

    @staticmethod
    def _range(account_id, start_at, as_of):
        if cutoff(start_at) > cutoff(as_of):
            raise ValueError("Start date follows the cutoff")
        return {"account": account_id, "start_at": start_at, "as_of": as_of}
