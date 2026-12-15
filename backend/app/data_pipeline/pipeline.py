import numpy as np

from app.data_pipeline.exporter import operational_tables
from app.data_pipeline.generators.accounts import accounts
from app.data_pipeline.generators.customers import customers
from app.data_pipeline.generators.institutions import institutions
from app.data_pipeline.generators.merchants import merchants
from app.data_pipeline.generators.transactions import transactions


def generate(config):
    rng = np.random.default_rng(config.random_seed)
    bank_rows = institutions(config)
    customer_rows = customers(config, rng)
    account_rows = accounts(config, customer_rows, bank_rows, rng)
    merchant_rows = merchants(config, account_rows, customer_rows, bank_rows, rng)
    transaction_rows, labels = transactions(config, customer_rows, account_rows, bank_rows, merchant_rows, rng)
    return operational_tables(dict(institutions=bank_rows, customers=customer_rows, accounts=account_rows,
                                   merchants=merchant_rows, transactions=transaction_rows)), labels
