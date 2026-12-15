ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def prioritize(hits):
    strongest = max(hits, key=lambda hit: (ORDER[hit.technical_priority], hit.strength, hit.rule_id))
    independent = {hit.family for hit in hits if hit.data_availability == "available"}
    base = strongest.technical_priority
    why = f"Configured {base} review priority from {strongest.rule_id}."
    if base == "CRITICAL":
        why += " The configured operational failure count and configured unsuccessful share were both met."
    elif (base == "LOW" and len(independent) >= 2) or (base == "MEDIUM" and len(independent) >= 3):
        base = "HIGH" if base == "MEDIUM" else "MEDIUM"
        why += " One tier added for independent indicator families: " + ", ".join(sorted(independent)) + "."
    elif len(hits) > 1:
        why += " The independent-family evidence did not meet the escalation threshold."
    if strongest.rule_id == "R09":
        why += " A linked customer complaint is a review request."
    return base, why
