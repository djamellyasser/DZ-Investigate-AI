from datetime import timedelta
from pathlib import Path

from reportlab.pdfgen import canvas

from app.data_pipeline.enrichment.config import DOC_STATES
from app.data_pipeline.enrichment.provenance import (
    DOCUMENT, VERIFICATION, WATERMARK, canonical_json, content_hash, file_hash,
)

TITLES = {
    "fictional_identity": ("Fiche d'identité simulée", "بطاقة بيانات خيالية"),
    "employment_certificate": ("Attestation d'activité salariée", "شهادة عمل خيالية"),
    "salary_statement": ("Relevé de salaire simulé", "كشف راتب خيالي"),
    "proof_of_residence": ("Déclaration de résidence", "إثبات إقامة خيالي"),
    "commercial_registration": ("Fiche d'activité commerciale simulée", "سجل نشاط تجاري خيالي"),
    "invoice": ("Facture commerciale simulée", "فاتورة خيالية"),
    "commercial_contract": ("Convention commerciale simulée", "عقد تجاري خيالي"),
    "bank_statement": ("Extrait de compte simulé", "كشف حساب خيالي"),
    "source_of_funds": ("Déclaration d'origine des fonds", "تصريح بمصدر الأموال"),
    "payment_receipt": ("Reçu de paiement simulé", "إيصال دفع خيالي"),
    "pension_certificate": ("Attestation de pension simulée", "شهادة معاش خيالية"),
    "scholarship_certificate": ("Attestation de bourse simulée", "شهادة منحة خيالية"),
}
TRANSACTION_TYPES = {"invoice", "payment_receipt"}


def status_at(document, day):
    """Project availability and verification using dates that were known on day."""
    if document["requested_date"] > day:
        return None
    submitted = document["submission_date"]
    if submitted is None or submitted > day:
        return "missing"
    if document["expiration_date"] is not None and day > document["expiration_date"]:
        return "expired"
    when = document["verification_date"]
    if when is not None and when <= day:
        return document["verification_status"]
    return "pending_verification" if document["verification_requested_date"] is not None and document["verification_requested_date"] <= day else "available"


def profile_types(customer):
    common = ["fictional_identity", "proof_of_residence"]
    if customer["employment_status"] == "employed":
        return common + ["employment_certificate", "salary_statement", "bank_statement", "payment_receipt", "source_of_funds"]
    if customer["customer_type"] in ("merchant", "sme", "self_employed"):
        return common + ["commercial_registration", "invoice", "commercial_contract", "source_of_funds", "bank_statement", "payment_receipt"]
    subtype = {"student": "scholarship_certificate", "retiree": "pension_certificate"}.get(
        customer["customer_type"], "source_of_funds",
    )
    return common + [subtype, "payment_receipt", "source_of_funds", "bank_statement"]


def display_text(kind, did, customer, amount):
    title, arabic = TITLES[kind]
    local = f"{title} — Référence {did}. Wilaya : {customer['wilaya']}."
    if amount is not None:
        local += f" Montant déclaré : {amount // 100},{amount % 100:02d} DZD."
    if any("\u0600" <= char <= "\u06ff" for char in customer["first_name"]):
        local += f"\n{arabic} — وثيقة لأغراض المحاكاة فقط."
    return local


def generate(inputs, config, rng, kyc_profiles, start):
    as_of = config.as_of_date
    current = {p["customer_id"]: p for p in kyc_profiles if p["is_current"]}
    customers = list(inputs.customers.values())
    rows = []
    for i in range(config.documents.target_records):
        cid = customers[i % len(customers)]["customer_id"]
        customer = inputs.customers[cid]
        types = profile_types(customer)
        round_no = i // len(customers)
        # Reserve a coherent profile type for the third slot, then vary supporting evidence.
        kind = types[round_no] if round_no < 3 else rng.choice(types[3:])
        state = rng.choices(DOC_STATES, [config.documents.status_weights[s] for s in DOC_STATES])[0]
        own = {a["account_id"] for a in inputs.accounts_by_customer[cid]}
        candidate = [t for t in inputs.transactions_by_customer[cid]
                     if t["timestamp"].date() <= as_of and t["transaction_status"] == "completed"
                     and (kind != "invoice" or t["transaction_type"] in {"Business revenue", "Business operating expense", "Merchant payment", "Card payment"})]
        tx = rng.choice(candidate) if kind in TRANSACTION_TYPES and candidate else None
        aid = next((tx[k] for k in ("sender_account_id", "receiver_account_id") if tx[k] in own), None) if tx else None
        if aid is None and kind in {"bank_statement", "commercial_contract", "invoice"}:
            aid = inputs.accounts_by_customer[cid][0]["account_id"]

        first = max(start, customer["registration_date"],
                    tx["timestamp"].date() if tx else start,
                    inputs.accounts[aid]["opening_date"] if aid else start)
        issue = first + timedelta(days=rng.randrange((as_of - first).days + 1))
        request = issue
        submission = (issue + timedelta(days=rng.randrange(min(15, (as_of - issue).days) + 1))
                      if state != "missing" else None)
        if state == "expired" and submission == as_of:
            state = "available"
        expires = submission + timedelta(days=rng.randrange((as_of - submission).days)) if state == "expired" else None
        if state in {"verified", "inconsistent", "pending_verification"}:
            verification_request = submission
        else:
            verification_request = None
        verification = min(as_of, submission + timedelta(days=rng.randint(1, 12))) if state in {"verified", "inconsistent"} else None
        outcome = state if verification else "not_verified"
        did = f"DZ-DOC-{i + 1:07d}"
        amount = tx["amount_dzd"] if tx else current[cid]["declared_monthly_income_centimes"] if kind in {"salary_statement", "pension_certificate", "scholarship_certificate"} else None
        metadata = canonical_json({"template": kind, "currency": "DZD", "wilaya": customer["wilaya"],
                                   "amount_centimes": amount, "document_reference": did})
        body = display_text(kind, did, customer, amount) if submission is not None else None
        rows.append(dict(
            document_id=did, customer_id=cid, account_id=aid, transaction_id=tx["transaction_id"] if tx else None,
            document_type=kind, document_title=TITLES[kind][0], issue_date=issue if submission else None,
            expiration_date=expires, submission_date=submission, requested_date=request,
            verification_requested_date=verification_request, verification_date=verification,
            verification_status=outcome, document_status=state, extracted_text=body,
            structured_metadata=metadata if body else None,
            content_hash=content_hash(body, metadata) if body else None,
            file_path=None, file_sha256=None, synthetic=True, source=DOCUMENT,
            verification_source=VERIFICATION if verification else None,
        ))
    return rows


def render_samples(rows, config, rng, output: Path):
    if not config.documents.generate_pdf_samples:
        return
    eligible = [row for row in rows if row["submission_date"] is not None]
    count = min(config.documents.pdf_sample_count, len(eligible))
    for row in sorted(rng.sample(eligible, count), key=lambda x: x["document_id"]):
        relative = f"documents/{row['document_id']}.pdf"
        path = output / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf = canvas.Canvas(str(path), pagesize=(595, 842), invariant=1, pageCompression=1)
        pdf.setTitle(row["document_title"])
        pdf.setAuthor("DZ-BankSim — simulation")
        pdf.setFillColorRGB(0.47, 0.08, 0.08)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawCentredString(297, 790, WATERMARK)
        pdf.setFillColorRGB(0.12, 0.15, 0.18)
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(54, 728, row["document_title"])
        pdf.setFont("Helvetica", 11)
        text = pdf.beginText(54, 680)
        for line in (f"Référence de simulation : {row['document_id']}",
                     f"Émis le {row['issue_date'].isoformat()}",
                     f"Déposé le {row['submission_date'].isoformat()}",
                     "", row["extracted_text"].splitlines()[0], "",
                     "Support pédagogique sans signature ni cachet."):
            text.textLine(line)
        pdf.drawText(text)
        pdf.setFillColorRGB(0.47, 0.08, 0.08)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawCentredString(297, 58, WATERMARK)
        pdf.showPage()
        pdf.save()
        row["file_path"], row["file_sha256"] = relative, file_hash(path)


def view_at(document, day):
    """Return a historical view with unavailable content and results removed."""
    state = status_at(document, day)
    if state is None:
        return None
    projected = document | {"document_status": state}
    if state == "missing":
        for key in ("issue_date", "expiration_date", "submission_date", "extracted_text",
                    "structured_metadata", "content_hash", "file_path", "file_sha256"):
            projected[key] = None
    request = projected["verification_requested_date"]
    if request is not None and request > day:
        projected["verification_requested_date"] = None
    verification = projected["verification_date"]
    if verification is None or verification > day:
        projected.update(verification_date=None, verification_status="not_verified", verification_source=None)
    return projected
