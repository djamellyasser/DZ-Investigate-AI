class Ledger:
    """Keep tracked balances and an exact signed total for external movements."""

    def __init__(self, accounts):
        self.balances = {a["account_id"]: int(a["opening_balance_dzd"]) for a in accounts}
        self.external_net = 0

    def post(self, sender, receiver, amount, status):
        if status != "completed":
            return
        if sender is not None:
            if self.balances[sender] < amount:
                raise ValueError("Completed transaction exceeds available balance")
            self.balances[sender] -= amount
        else:
            self.external_net += amount
        if receiver is not None:
            self.balances[receiver] += amount
        else:
            self.external_net -= amount
