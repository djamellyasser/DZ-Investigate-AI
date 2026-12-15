from app.monitoring.rules.activity import (
    activity_spike, business_activity, channel_change, counterparty_anomaly, fund_movement, payment_failures, unusual_amount,
)
from app.monitoring.rules.declarations import disputed_transaction, income_discrepancy, kyc_inconsistency

RULES = {
    "R01": unusual_amount, "R02": activity_spike, "R03": income_discrepancy, "R04": counterparty_anomaly,
    "R05": fund_movement, "R06": channel_change, "R07": payment_failures, "R08": kyc_inconsistency,
    "R09": disputed_transaction, "R10": business_activity,
}
CUSTOMER_RULES = {"R03", "R08"}
