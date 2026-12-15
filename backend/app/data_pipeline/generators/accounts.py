from datetime import timedelta


def accounts(config, customers, institutions, rng):
    result = []
    for index in range(config.accounts):
        primary = index < len(customers)
        customer = customers[index] if primary else customers[int(rng.integers(len(customers)))]
        institution = institutions[index % len(institutions)] if index < len(institutions) else institutions[int(rng.integers(len(institutions)))]
        business = config.segments[customer["customer_type"]].business
        if primary and business:
            kind = "Business account"
        elif not primary and rng.random() < 0.60:
            kind = "Savings account"
        elif institution["institution_type"] == "Postal financial institution":
            kind = "Postal current account"
        else:
            kind = "Current account"
        opening = max(customer["registration_date"], config.history_start - timedelta(days=int(rng.integers(5, 500))))
        balance = max(config.opening_balance_floor_dzd * 100,
                      round(customer["monthly_income_dzd"] * rng.uniform(*config.opening_balance_income_months)))
        result.append(dict(account_id=f"DZ-ACC-{index + 1:07d}", customer_id=customer["customer_id"],
                           institution_id=institution["institution_id"], account_type=kind, opening_date=opening,
                           opening_balance_dzd=balance, current_balance_dzd=balance,
                           currency=config.currency, account_status="active"))
    return result
