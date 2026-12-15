from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.helpers import source
from app.tools.schemas import CustomerOut


def get_customer_profile(repo, args, ctx, registry):
    customer = repo.history.customer(ctx.customer_id, as_of=ctx.date_cutoff)
    if customer is None:
        raise ToolError("not_found", "customer_cutoff", "Customer is unavailable at this cutoff.")
    customer = dict(customer)
    customer["registration_date"] = customer["registration_date"].isoformat()
    kyc = repo.history.kyc(ctx.customer_id, as_of=ctx.date_cutoff)
    accounts = [a for a in repo.history.accounts(ctx.customer_id, as_of=ctx.date_cutoff) if a["account_id"] in ctx.account_ids]
    profiles = repo.financial(ctx)
    refs = [source("customer", ctx.customer_id, ctx), *(source("account", a["account_id"], ctx) for a in accounts)]
    verification = None
    if kyc:
        refs.append(source("kyc_profile", kyc["kyc_id"], ctx))
        verification = {k: kyc[k] for k in ("verification_status", "verification_date", "last_review_date", "verification_source")}
    refs.extend(source("financial_profile", row["financial_profile_id"], ctx) for row in profiles)
    missing = []
    if kyc is None:
        missing.append("A KYC version was unavailable.")
    elif not kyc["verification_date"]:
        missing.append("No KYC verification date was available at the cutoff.")
    if not profiles:
        missing.append("No financial snapshot was available at the cutoff.")
    data = CustomerOut(customer=customer, declarations={k: v for k, v in kyc.items() if k not in
                        {"verification_status", "verification_date", "last_review_date", "verification_source"}} if kyc else None,
                       simulated_verification=verification, accounts=accounts,
                       financial_profile_ids=[row["financial_profile_id"] for row in profiles],
                       missing_information=missing)
    return Answer(data, refs, ["Phase 1 profile income and KYC income are declarations. Observed values are in available financial snapshots."])
