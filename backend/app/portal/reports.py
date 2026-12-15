"""A4 report rendering from immutable evidence and a selected report revision."""
from io import BytesIO
import json
import re

from app.agents.report_analysis import dzd
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BURGUNDY = colors.HexColor("#8B1538")
INK = colors.HexColor("#111827")


def render_pdf(case, revision, customer=None, graph=None):
    buffer = BytesIO()
    approved = (revision.get("review") or {}).get("disposition") == "reviewed"
    draft = case["summary"]["draft"]
    alert = case["summary"].get("alert", {})
    analysis = revision.get("analysis") or draft.get("analysis") or {}
    french = revision.get("language", analysis.get("language", "en")) == "fr"
    labels = {
        "HUMAN REVIEWED": "VALIDÉ PAR UN ANALYSTE", "DRAFT — PENDING APPROVAL": "BROUILLON — EN ATTENTE DE VALIDATION",
        "Executive summary": "Résumé exécutif", "Customer profile": "Profil du client",
        "Financial relationships": "Relations financières", "Verified financial findings and evidence": "Constats financiers vérifiés et preuves",
        "Observation": "Observation", "Value": "Valeur", "Source references": "Références sources",
        "Regulatory references": "Références réglementaires", "Alternative hypotheses": "Hypothèses alternatives",
        "Missing information and limitations": "Informations manquantes et limites",
        "Investigation conclusion": "Conclusion de l’enquête", "Recommended next steps": "Prochaines étapes recommandées",
        "Analyst observations": "Observations de l’analyste", "Human validation": "Validation humaine",
        "Confidential  |  Synthetic banking investigation": "Confidentiel  |  Enquête bancaire sur données synthétiques",
        "Historical cutoff": "Date limite historique", "Alert": "Alerte", "Verified regulatory source": "Source réglementaire vérifiée",
        "Official passage": "Passage officiel", "Review relevance": "Pertinence pour l’examen",
        "Unverified analyst text": "Texte de l’analyste non vérifié", "None recorded.": "Aucun élément enregistré.",
        "No verified citations were returned.": "Aucune référence vérifiée n’a été fournie.",
    }
    def text(value):
        return labels.get(value, value) if french else value
    label = text("HUMAN REVIEWED" if approved else "DRAFT — PENDING APPROVAL")
    verified = {fact["id"]: fact["description"] for fact in draft["facts"]}

    def money_text(value):
        return re.sub(r"(-?[0-9]+) centimes\b", lambda match: dzd(int(match[1])), str(value))

    def fact_value(fact):
        args, value = fact["verification_arguments"], fact["value"]
        monetary = str(args.get("field") or "").endswith("_centimes") or args["claim_type"] == "transaction_amount"
        return dzd(value) if monetary and type(value) is int else json.dumps(value, ensure_ascii=False)

    def references(ids):
        return "; ".join(f"{identifier} ({money_text(verified[identifier])})" for identifier in ids if identifier in verified)

    styles = getSampleStyleSheet()
    styles["Title"].alignment = TA_LEFT
    styles["Title"].textColor = INK
    styles["Heading2"].textColor = BURGUNDY
    compact = ParagraphStyle("Evidence", parent=styles["BodyText"], fontSize=8, leading=11, splitLongWords=True)

    def paragraph(value, style="BodyText"):
        return Paragraph(escape(money_text(value)).replace("\n", "<br/>"), styles[style] if isinstance(style, str) else style)

    def section(title, values):
        story.append(paragraph(text(title), "Heading2"))
        story.extend(paragraph(value) for value in values)
        story.append(Spacer(1, 5))

    def table(rows):
        data = [[paragraph(value, compact) for value in row] for row in rows]
        result = Table(data, colWidths=[47*mm, 55*mm, 72*mm], repeatRows=1)
        result.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#F8EAF0")),
                                   ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F7F8FA")]),
                                   ("VALIGN", (0,0), (-1,-1), "TOP"), ("TOPPADDING", (0,0), (-1,-1), 7),
                                   ("BOTTOMPADDING", (0,0), (-1,-1), 7)]))
        return result

    story = [paragraph(revision["title"], "Title"), paragraph(label, "Heading2"),
             paragraph(f'{case["id"]} · Revision {revision["version"]} · {revision["created_at"].date()}'),
             paragraph(f'Historical cutoff {case["cutoff"].isoformat()}')]
    section("Executive summary", [
        f'Alert {case["alert_id"]} · {alert.get("alert_type", "Unspecified")} · {alert.get("priority", "Unspecified")}',
        *(analysis.get("summary") or [f'{len(draft["facts"])} verified observations in this investigation draft.']),
    ])
    profile = (customer or {}).get("customer") or {}
    section("Customer profile", [
        f'{profile.get("customer_id", alert.get("customer_id", "Unavailable"))} · {profile.get("customer_type", "Profile unavailable")}',
        f'{profile.get("wilaya", "")} {profile.get("occupation", "")}'.strip(),
        *analysis.get("profile", []),
    ])
    if analysis.get("relationships"):
        section("Financial relationships", analysis["relationships"])
    elif graph:
        metrics = graph["analytics"]
        section("Financial relationships", [
            f'{len(graph["edges"])} retained directed relationships · {metrics["completed_transactions"]} completed movements.',
            "Connectivity alone cannot establish fraud.",
        ])
    section("Verified financial findings and evidence", analysis.get("financial", []))
    rows = [[text("Observation"), text("Value"), text("Source references")]] + [
        [fact["description"].replace(" in centimes", "").replace("_centimes", " (DZD)"), fact_value(fact),
         ", ".join(r["record_id"] for r in fact["references"]) or (fact.get("provenance") or {}).get("sha256", "")]
        for fact in draft["facts"] if fact["verification_arguments"]["claim_type"] != "regulatory_citation"
    ]
    story.append(table(rows))
    citations = [fact for fact in draft["facts"] if fact["verification_arguments"]["claim_type"] == "regulatory_citation"]
    regulatory = []
    for item in citations:
        meta = analysis.get("citations", {}).get(item["id"], {})
        value = item["value"]
        translated_passage = meta.get("translated_text")
        excerpt = " ".join(((meta.get("text") or "") if french else (translated_passage or "")).split())
        title = meta.get("document_title") if french else meta.get("translated_document_title")
        regulatory.append(f'Citation {item["id"]} · {title or ("Verified regulatory source" if not french else text("Verified regulatory source"))} · Article {value["article_number"]} · '
                          f'PDF pages {value["pdf_pages"]}\n{value["source_url"]}')
        if not french and not translated_passage:
            regulatory.append("Regulatory passage translation unavailable. Review the original source in the Evidence Center.")
        elif excerpt:
            short = excerpt if len(excerpt) <= 650 else excerpt[:650].rsplit(" ", 1)[0] + " …"
            regulatory.append(f'{text("Official passage") if french else "Unofficial English translation"}: “{short}”')
        rule = alert.get("alert_type")
        focus = {"R01": "documenting and reviewing the unusual amount and its economic purpose",
                 "R09": "reviewing the complaint, transaction records and handling history",
                 "R10": "reviewing whether settlement receipts align with documented business activity"}.get(rule, "reviewing the monitoring observation")
        topics = {
            "vigilance": "customer due diligence", "origine des fonds": "source-of-funds records",
            "réclamation": "complaint handling", "conservation": "record retention",
            "عمليات": "transaction controls", "اليقظة": "customer due diligence",
        }
        matched = list(dict.fromkeys(topic for term, topic in topics.items() if term in excerpt.casefold()))
        relevance = f"The excerpt addresses {', '.join(matched)}. " if matched else "The excerpt is a research lead. "
        regulatory.append(f"{text('Review relevance')}: {relevance}Consult the provision when {focus}. "
                          "The citation does not establish that the provision applies to the institution or that a breach occurred.")
    section("Regulatory references", regulatory or ["No verified citations were returned."])
    hypotheses = []
    for check in analysis.get("hypotheses", []):
        hypotheses.append(f'{check["hypothesis"].replace("_", " ").capitalize()} (untested): {check["rationale"]}')
        hypotheses.append(f'Supporting evidence: {references(check["support"]) or "No direct supporting evidence identified."} '
                          f'Contradictory evidence: {references(check["contradiction"]) or "No direct contradiction identified."} '
                          f'Missing information: {check["missing"]}')
    section("Alternative hypotheses", hypotheses or [item.replace("_", " ") for item in draft["alternatives_to_test"]] or ["None recorded."])
    section("Missing information and limitations", [
        *(value.replace("_", " ") for value in draft["missing_information"]), *draft["uncertainties"],
    ] or ["None recorded."])
    if analysis.get("conclusion"):
        section("Investigation conclusion", [analysis["conclusion"]])
        section("Recommended next steps", analysis["next_steps"])
    section("Analyst observations", [revision["observations"] or "None recorded."])
    for key, value in (revision.get("sections") or {}).items():
        if value.strip():
            section("Analyst amendment — " + key.replace("_", " ").capitalize(), [value, "Unverified analyst text"])
    review = revision.get("review")
    section("Human validation", [f'{review["reviewer"]} · {review["disposition"]}', review["notes"]] if review else [label])

    def page(canvas, doc):
        width, height = A4
        canvas.setFillColor(BURGUNDY)
        canvas.rect(0, height-6*mm, width, 6*mm, fill=1, stroke=0)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(18*mm, height-13*mm, "DZ-INVESTIGATE AI")
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(width-18*mm, height-13*mm, label)
        canvas.drawString(18*mm, 11*mm, text("Confidential  |  Synthetic banking investigation"))
        canvas.drawRightString(width-18*mm, 11*mm, f"Page {doc.page}")

    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=21*mm,
                      bottomMargin=18*mm, title=revision["title"], author="DZ-Investigate AI").build(
                          story, onFirstPage=page, onLaterPages=page)
    return buffer.getvalue()
