from datetime import timedelta

from app.data_pipeline.enrichment.account_profiles import account_purpose, authorized_channels
from app.data_pipeline.enrichment.config import KYC_STATES
from app.data_pipeline.enrichment.provenance import DECLARATION, VERIFICATION


def profile_at(profiles, day):
    return next((p for p in profiles if p["recorded_date"] <= day and p["valid_from"] <= day
                 and (p["valid_until"] is None or day < p["valid_until"])), None)


def verification_at(profile, day):
    if profile["recorded_date"] > day:
        return None
    if profile["last_review_date"] > day:
        return "pending"
    if profile["verification_status"] in {"verified", "expired"}:
        return "expired" if profile["next_review_date"] < day else "verified"
    return profile["verification_status"]


def generate(inputs, config, rng, faker, history_start):
    as_of = config.as_of_date
    rows = []
    for cid, customer in inputs.customers.items():
        accounts = inputs.accounts_by_customer[cid]
        channels = sorted({channel for a in accounts for channel in
                           authorized_channels(a, inputs.institutions[a["institution_id"]])})
        income = customer["monthly_income_dzd"]
        employed = customer["employment_status"] == "employed"
        employer = f"DZ-SIM Employeur {faker.bothify('???-###').upper()}" if employed else None
        status = rng.choices(KYC_STATES, [config.kyc.status_weights[s] for s in KYC_STATES])[0]
        historical = (config.kyc.generate_historical_versions and rng.random() < config.kyc.historical_fraction
                      and (as_of - history_start).days > 2)
        start = customer["registration_date"]
        starts = [start]
        if historical:
            starts.append(max(start + timedelta(days=1),
                              history_start + timedelta(days=rng.randrange(1, (as_of - history_start).days))))
        for offset, begin in enumerate(starts):
            current = offset == len(starts) - 1
            finish = None if current else starts[offset + 1]
            outcome = status if current else "verified"
            horizon = as_of if current else finish - timedelta(days=1)
            review = min(horizon, begin + timedelta(days=12))
            verification = review if outcome in {"verified", "expired"} else None
            next_review = review + timedelta(days=365)
            if current and outcome == "verified":
                next_review = max(next_review, as_of + timedelta(days=30))
            if outcome == "expired":
                if review < as_of:
                    next_review = min(review + timedelta(days=rng.randint(45, 120)), as_of - timedelta(days=1))
                else:
                    # A new version cannot have already expired on its recording day.
                    outcome, verification = "requires_update", None
            rows.append(dict(
                kyc_id=f"DZ-KYC-{cid.rsplit('-', 1)[1]}-{offset + 1:02d}", customer_id=cid,
                customer_type=customer["customer_type"], declared_occupation=customer["occupation"],
                employment_status=customer["employment_status"], employer_name=employer,
                declared_monthly_income_centimes=income, declared_annual_income_centimes=12 * income,
                income_source=customer["income_source"], source_of_funds=customer["income_source"],
                account_purpose=account_purpose(accounts[0]["account_type"]),
                expected_monthly_inflow_centimes=income, expected_monthly_outflow_centimes=income * 4 // 5,
                expected_transaction_count=12 if customer["customer_type"] in {"student", "retiree"} else 24,
                expected_payment_channels=channels, verification_status=outcome,
                verification_date=verification, last_review_date=review, next_review_date=next_review,
                valid_from=begin, valid_until=finish, recorded_date=begin, is_current=current,
                verification_source=VERIFICATION, source=DECLARATION, synthetic=True,
            ))
    return rows


def view_at(profiles, day):
    profile = profile_at(profiles, day)
    if profile is None:
        return None
    projected = profile | {"verification_status": verification_at(profile, day), "valid_until": None, "is_current": True}
    if profile["last_review_date"] > day:
        projected.update(last_review_date=None, next_review_date=None, verification_date=None, verification_source=None)
    return projected
