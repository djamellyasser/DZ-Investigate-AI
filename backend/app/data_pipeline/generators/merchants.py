from app.data_pipeline.domain import CATEGORIES


def merchants(config, accounts, customers, institutions, rng):
    customer_by_id = {row["customer_id"]: row for row in customers}
    bank_by_id = {row["institution_id"]: row for row in institutions}
    pool = sorted(rng.permutation(accounts), key=lambda a: a["account_type"] != "Business account")
    weights = [config.merchant_category_weights[name] for name in CATEGORIES]
    total = sum(weights)
    rows = []
    for index, account in enumerate(pool[:config.merchants]):
        category = CATEGORIES[index] if index < len(CATEGORIES) else str(
            rng.choice(CATEGORIES, p=[weight / total for weight in weights])
        )
        customer = customer_by_id[account["customer_id"]]
        bank = bank_by_id[account["institution_id"]]
        # Settlement accounts need a transactional product.
        account["account_type"] = "Business account"
        channels = [c for c in ("TPE", "Internet", "QR") if c in bank["supported_payment_channels"]
                    and (c != "TPE" or category != "Online commerce")]
        rows.append(dict(merchant_id=f"DZ-MER-{index + 1:05d}",
                         merchant_name=f"DZ-SIM Commerce {index + 1:05d}", merchant_category=category,
                         wilaya=customer["wilaya"], account_id=account["account_id"],
                         supported_payment_channels=channels))
    return rows
