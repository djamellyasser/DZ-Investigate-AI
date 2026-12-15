from sqlalchemy import ARRAY, BigInteger, CheckConstraint, Date, DateTime, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.base import Base
from app.models.common import choices, col, key, nonnegative, table, texts


class Institution(Base):
    __table__ = table("institutions", key("institution_id"), *texts("institution_name institution_type country"),
                      col("supported_payment_channels", ARRAY(Text)), col("source"),
                      choices("institution_type", "Commercial bank", "Public-style bank", "Private-style bank", "Postal financial institution"))


class Customer(Base):
    __table__ = table("customers", key("customer_id"), *texts("first_name last_name"), col("age", Integer),
                      *texts("wilaya municipality occupation employment_status customer_type"),
                      col("monthly_income_centimes", BigInteger), col("income_source"), col("registration_date", Date),
                      col("source"), nonnegative("monthly_income_centimes"), CheckConstraint("age BETWEEN 18 AND 100"))
    accounts = relationship("Account", back_populates="customer")


class Account(Base):
    __table__ = table("accounts", key("account_id"), col("customer_id", fk="customers.customer_id"),
                      col("institution_id", fk="institutions.institution_id"), col("account_type"),
                      col("opening_date", Date), col("opening_balance_centimes", BigInteger),
                      col("current_balance_centimes", BigInteger), *texts("currency account_status source"),
                      nonnegative("opening_balance_centimes current_balance_centimes"),
                      choices("currency", "DZD"), choices("account_status", "active"),
                      choices("account_type", "Current account", "Savings account", "Business account", "Postal current account"),
                      UniqueConstraint("account_id", "customer_id"), UniqueConstraint("account_id", "customer_id", "institution_id"),
                      Index("ix_accounts_customer", "customer_id"), Index("ix_accounts_institution", "institution_id"))
    customer = relationship(Customer, back_populates="accounts")
    institution = relationship(Institution)


class Merchant(Base):
    __table__ = table("merchants", key("merchant_id"), *texts("merchant_name merchant_category wilaya"),
                      col("settlement_account_id", fk="accounts.account_id"),
                      col("supported_payment_channels", ARRAY(Text)), col("source"),
                      UniqueConstraint("merchant_id", "settlement_account_id"))
    settlement_account = relationship(Account)


class Transaction(Base):
    __table__ = table("transactions", key("transaction_id"), col("timestamp", DateTime(timezone=True)),
                      col("sender_account_id", nullable=True, fk="accounts.account_id"),
                      col("receiver_account_id", nullable=True, fk="accounts.account_id"),
                      col("amount_centimes", BigInteger), *texts("currency transaction_type payment_channel payment_instrument"),
                      col("merchant_id", nullable=True), *texts("transaction_status description source"),
                      ForeignKeyConstraint(["merchant_id", "receiver_account_id"],
                                           ["banking.merchants.merchant_id", "banking.merchants.settlement_account_id"], ondelete="RESTRICT"),
                      CheckConstraint("amount_centimes > 0"),
                      CheckConstraint("sender_account_id IS DISTINCT FROM receiver_account_id"),
                      CheckConstraint("merchant_id IS NULL OR receiver_account_id IS NOT NULL"),
                      CheckConstraint("(sender_account_id IS NULL) = (transaction_type IN ('Salary payment','Income payment','Business revenue','Cash deposit'))"),
                      CheckConstraint("(receiver_account_id IS NULL) = (transaction_type IN ('ATM withdrawal','Business operating expense'))"),
                      CheckConstraint("(merchant_id IS NOT NULL) = (transaction_type IN ('Card payment','Merchant payment','Bill payment'))"),
                      choices("currency", "DZD"), choices("transaction_status", "completed", "failed", "rejected"),
                      Index("ix_transactions_sender_time", "sender_account_id", "timestamp", "transaction_id"),
                      Index("ix_transactions_receiver_time", "receiver_account_id", "timestamp", "transaction_id"),
                      Index("ix_transactions_timestamp", "timestamp"), Index("ix_transactions_merchant", "merchant_id"))
