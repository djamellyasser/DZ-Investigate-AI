from datetime import datetime, timezone
from io import BytesIO

from pypdf import PdfReader

from app.portal.reports import render_pdf


def test_english_pdf_uses_revision_translation_and_preserves_source_metadata():
    case_id = "00000000-0000-0000-0000-000000000001"
    case = {"id": case_id, "alert_id": "ALERT-123", "cutoff": datetime(2025, 1, 2, tzinfo=timezone.utc),
        "summary": {"alert": {"alert_type": "R01", "priority": "HIGH"}, "draft": {
            "facts": [{"id": "citation-7", "description": "Retrieved regulatory citation",
                "value": {"article_number": "11", "pdf_pages": "4", "source_url": "https://regulator.example/doc.pdf"},
                "verification_arguments": {"claim_type": "regulatory_citation"}, "references": []}],
            "alternatives_to_test": [], "missing_information": [], "uncertainties": []}}}
    revision = {"title": "Investigation report", "version": 2, "created_at": datetime(2025, 1, 3, tzinfo=timezone.utc),
        "language": "en", "review": None, "observations": "", "sections": {},
        "analysis": {"summary": ["Verified movement of DZD 123.45."], "profile": [], "financial": [],
            "relationships": [], "hypotheses": [], "conclusion": "Further analyst review is required.",
            "next_steps": ["Review the supporting records."], "citations": {"citation-7": {
                "translated_document_title": "Regulation 11", "translated_text": "Article 11 … applies.",
                "translation_label": "Unofficial English translation", "original_document_title": "Règlement 11",
                "original_text": "Article 11 … s’applique."}}}}
    pdf = render_pdf(case, revision)
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    assert "Verified movement of DZD 123.45." in text
    assert "Unofficial English translation" in text and "Article 11 … applies." in text
    assert "citation-7" in text and "Article 11" in text and "PDF pages 4" in text
    assert "https://regulator.example/doc.pdf" in text
    assert "Règlement 11" not in text and "s’applique" not in text
