from app.data_pipeline.accounting import Ledger
from app.data_pipeline.behavior_engine import Behavior
from app.data_pipeline.domain import ROUTES, SOURCE, instrument_for
from app.data_pipeline.scenarios import evidence, plan_cases


def transactions(config, customers, accounts, institutions, merchants, rng):
    behavior = Behavior(config, customers, accounts, institutions, merchants, rng)
    ledger = Ledger(accounts)
    cases = plan_cases(config)
    rows, labels = [], []
    events = sorted(behavior.plan(cases), key=lambda event: event.timestamp)
    for index, event in enumerate(events, start=1):
        case = cases[event.case] if event.case is not None else None
        name = event.route or str(rng.choice(behavior.options[event.account], p=behavior.weights[event.account]))
        route = ROUTES[name]
        sender, receiver, merchant_id = behavior.target(event.account, name)
        amount = behavior.amount(event, name, case, merchant_id)
        draw = rng.random()
        if event.route in {"salary", "income", "business_revenue"} or case:
            status = "completed"
        elif draw < config.failed_probability:
            status = "failed"
        elif (draw < config.failed_probability + config.rejected_probability
              or (sender is not None and ledger.balances[sender] < amount)):
            status = "rejected"
        else:
            status = "completed"

        ledger.post(sender, receiver, amount, status)
        customer = behavior.customer(event.account)
        bank = behavior.institution(event.account)
        arabic = any("\u0600" <= char <= "\u06ff" for char in customer["first_name"])
        row = dict(
            transaction_id=f"DZ-TXN-{index:09d}", timestamp=event.timestamp,
            sender_account_id=sender, receiver_account_id=receiver, amount_dzd=amount,
            currency=config.currency, transaction_type=route.purpose, payment_channel=route.channel,
            payment_instrument=instrument_for(route, bank["institution_type"]), merchant_id=merchant_id,
            transaction_status=status, description=route.arabic if arabic else route.french,
            source=SOURCE,
        )
        rows.append(row)
        if case:
            labels.append(evidence(case, row, customer))

    for account in accounts:
        account["current_balance_dzd"] = ledger.balances[account["account_id"]]
    return rows, sorted(labels, key=lambda row: row["case_id"])
