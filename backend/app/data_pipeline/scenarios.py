"""Fictional review evidence and expectations, written outside operational data."""

CASES = {
    "normal": ("Cash receipt falls within the modeled range for routine deposits.", "Routine activity given the observed history."),
    "legitimate_unusual": ("A fictional asset-sale receipt matches the amount and date of this unusual deposit.",
                          "Consider the documented asset sale as a legitimate explanation and verify independently if needed."),
    "potentially_suspicious": ("The cash receipt is large relative to the recorded monthly income. Its source is unverified.",
                               "Request provenance and consider legitimate explanations. The record does not establish wrongdoing."),
    "incomplete_information": ("The account ledger shows a receipt but the supporting record omits its source.",
                               "Identify the missing evidence and leave the conclusion open."),
    "contradictory_information": ("A fictional supporting statement gives an amount different from the ledger.",
                                  "Flag the discrepancy and reconcile the source records before drawing a conclusion."),
}


def plan_cases(config):
    return [{"index": i, "kind": kind} for i, kind in enumerate(
        kind for kind in CASES for _ in range(config.scenarios.get(kind, 0))
    )]


def evidence(case, tx, customer):
    kind = case["kind"]
    observation, expectation = CASES[kind]
    supported_amount = tx["amount_dzd"]
    if kind == "contradictory_information":
        supported_amount += 500_000
    elif kind in {"potentially_suspicious", "incomplete_information"}:
        supported_amount = None
    return dict(case_id=f"DZ-EVAL-{case['index'] + 1:05d}", scenario_kind=kind,
                transaction_id=tx["transaction_id"], ledger_amount_minor=tx["amount_dzd"],
                reported_amount_minor=supported_amount, monthly_income_minor=customer["monthly_income_dzd"],
                evidence=observation, expected_review=expectation)
