from app.data_pipeline.domain import INSTITUTION_TYPES, SOURCE


def institutions(config):
    rows = []
    for index in range(config.banks):
        # Include a postal-style institution even in small multi-institution runs.
        types = (INSTITUTION_TYPES[0], INSTITUTION_TYPES[3], *INSTITUTION_TYPES[1:3])
        kind = types[index % len(types)]
        channels = ["Bank transfer", "Branch", "ATM", "TPE", "Internet", "Mobile"]
        if kind != "Public-style bank":
            channels.append("QR")
        code = f"DZ-BANK-{index + 1:02d}"
        rows.append(dict(institution_id=code, institution_name=code, institution_type=kind,
                         country=config.country, supported_payment_channels=channels, source=SOURCE))
    return rows
