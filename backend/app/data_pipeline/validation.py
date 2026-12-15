from collections import Counter

from app.data_pipeline.accounting import Ledger
from app.data_pipeline.behavior_engine import window
from app.data_pipeline.domain import (
    ACCOUNT_TYPES, CATEGORIES, INSTITUTION_TYPES, ROUTE_BY_FIELDS, ROUTES, SOURCE, STATUSES,
    UTILITY_CATEGORIES, WILAYAS, instrument_for, supports_account,
)
from app.data_pipeline.exporter import SCHEMAS


def validate(tables, config):
    errors = Counter()
    start, end = window(config)
    expected = dict(institutions=config.banks, customers=config.customers, accounts=config.accounts,
                    merchants=config.merchants, transactions=config.transactions)
    counts = {name: len(table) for name, table in tables.items()}
    nulls, duplicates = {}, {}
    if set(tables) != set(SCHEMAS):
        errors["table_names"] += 1

    for name, schema in SCHEMAS.items():
        table = tables.get(name)
        if table is None:
            errors["missing_table"] += 1
            continue
        if not table.schema.equals(schema, check_metadata=False):
            errors[f"{name}_schema"] += 1
            continue
        if len(table) != expected[name]:
            errors[f"{name}_row_count"] += 1
        nulls[name] = {field.name: table[field.name].null_count for field in schema}
        for field in schema:
            if not field.nullable and nulls[name][field.name]:
                errors[f"{name}_required_field"] += nulls[name][field.name]
        ids = table[schema.names[0]].to_pylist()
        duplicates[name] = len(ids) - len(set(ids))
        if duplicates[name]:
            errors[f"{name}_duplicate_ids"] += duplicates[name]
    if errors:
        return quality(counts, nulls, duplicates, errors)

    rows = {name: table.to_pylist() for name, table in tables.items()}
    banks = keyed(rows["institutions"], "institution_id")
    customers = keyed(rows["customers"], "customer_id")
    accounts = keyed(rows["accounts"], "account_id")
    merchants = keyed(rows["merchants"], "merchant_id")
    valid_channels = {route.channel for route in ROUTES.values()}
    for bank in banks.values():
        channels = bank["supported_payment_channels"]
        if (bank["institution_type"] not in INSTITUTION_TYPES or bank["country"] != config.country
                or bank["source"] != SOURCE or not channels or not set(channels) <= valid_channels):
            errors["institution_values"] += 1
    for customer in customers.values():
        if (customer["municipality"] not in WILAYAS.get(customer["wilaya"], ())
                or customer["customer_type"] not in config.segments or not 18 <= customer["age"] <= 100
                or customer["monthly_income_dzd"] <= 0 or customer["registration_date"] >= end.date()):
            errors["customer_values"] += 1
    for account in accounts.values():
        customer = customers.get(account["customer_id"])
        bank = banks.get(account["institution_id"])
        if (customer is None or bank is None or account["opening_date"] >= end.date()
                or (customer and account["opening_date"] < customer["registration_date"])):
            errors["account_relationship"] += 1
        if (account["account_type"] not in ACCOUNT_TYPES or account["account_status"] != "active"
                or account["currency"] != config.currency or account["opening_balance_dzd"] < 0
                or account["current_balance_dzd"] < 0
                or (account["account_type"] == "Postal current account" and
                    bank and bank["institution_type"] != "Postal financial institution")):
            errors["account_values"] += 1
    errors["customers_without_account"] = len(set(customers) - {a["customer_id"] for a in accounts.values()})
    for merchant in merchants.values():
        linked = accounts.get(merchant["account_id"])
        bank = banks.get(linked["institution_id"]) if linked else None
        channels = set(merchant["supported_payment_channels"])
        if (not linked or not bank or linked["account_type"] != "Business account"
                or not channels or not channels <= {"TPE", "Internet", "QR"}
                or not channels <= set(bank["supported_payment_channels"])):
            errors["merchant_relationship"] += 1
        if (merchant["wilaya"] not in WILAYAS or merchant["merchant_category"] not in CATEGORIES
                or (merchant["merchant_category"] == "Online commerce" and "TPE" in channels)):
            errors["merchant_values"] += 1

    ledger = Ledger(rows["accounts"])
    previous = start
    invalid = 0
    for tx in rows["transactions"]:
        issues = transaction_issues(tx, accounts, banks, merchants, config.currency, start, end, previous)
        previous = tx["timestamp"]
        if not issues:
            try:
                ledger.post(tx["sender_account_id"], tx["receiver_account_id"],
                            tx["amount_dzd"], tx["transaction_status"])
            except ValueError:
                issues.append("insufficient_balance")
        if issues:
            invalid += 1
            errors.update(issues)

    closing = sum(a["current_balance_dzd"] for a in accounts.values())
    opening = sum(a["opening_balance_dzd"] for a in accounts.values())
    errors["account_balance_mismatch"] = sum(
        a["current_balance_dzd"] != ledger.balances[aid] for aid, a in accounts.items()
    )
    difference = closing - opening - ledger.external_net
    if difference:
        errors["aggregate_balance_mismatch"] += 1
    return quality(counts, nulls, duplicates, errors, invalid_transactions=invalid, reconciliation={
        "opening_minor": opening, "external_net_minor": ledger.external_net,
        "closing_minor": closing, "difference_minor": difference,
    })


def keyed(rows, key):
    return {row[key]: row for row in rows}


def transaction_issues(tx, accounts, banks, merchants, currency, start, end, previous):
    sender, receiver = tx["sender_account_id"], tx["receiver_account_id"]
    when = tx["timestamp"]
    issues = []
    if not start <= when < end or when < previous:
        issues.append("transaction_timestamp")
    if tx["amount_dzd"] <= 0 or tx["currency"] != currency or tx["transaction_status"] not in STATUSES or tx["source"] != SOURCE:
        issues.append("transaction_values")
    route = ROUTE_BY_FIELDS.get((tx["transaction_type"], tx["payment_channel"]))
    if route is None:
        return issues + ["transaction_route"]
    if (sender is None) != (route.topology == "incoming") or (receiver is None) != (route.topology == "outgoing") or sender == receiver:
        issues.append("transaction_topology")
    channel = route.channel
    for aid in (sender, receiver):
        if aid is None:
            continue
        account = accounts.get(aid)
        bank = banks.get(account["institution_id"]) if account else None
        if account is None or bank is None or account["opening_date"] > when.date():
            issues.append("transaction_account")
        elif channel not in bank["supported_payment_channels"] or not supports_account(account["account_type"], channel):
            issues.append("transaction_channel")
    initiating = accounts.get(sender or receiver)
    bank = banks.get(initiating["institution_id"]) if initiating else None
    if not bank or tx["payment_instrument"] != instrument_for(route, bank["institution_type"]):
        issues.append("transaction_instrument")

    merchant = merchants.get(tx["merchant_id"])
    if route.topology in {"merchant", "bill"}:
        if (merchant is None or merchant["account_id"] != receiver or channel not in merchant["supported_payment_channels"]
                or (route.topology == "bill" and merchant["merchant_category"] not in UTILITY_CATEGORIES)):
            issues.append("transaction_merchant")
    elif tx["merchant_id"] is not None:
        issues.append("transaction_merchant")
    return issues


def quality(counts, nulls, duplicates, errors, **detail):
    failures = {key: count for key, count in errors.items() if count}
    return {"valid": not failures, "row_counts": counts, "missing_values": nulls,
            "duplicates": duplicates, "errors": failures, **detail}
