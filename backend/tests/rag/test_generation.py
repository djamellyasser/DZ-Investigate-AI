import pytest

from app.rag.generation import _validate_answer, greeting, response_language, stream_research


SOURCE = {"chunk_id": "verified-1", "document_title": "Regulation 24-03", "document_number": "24-03",
          "article_number": "16", "pdf_pages": [4, 4], "text": "Les banques mettent en place des mesures de vigilance.",
          "language": "fr", "applicability_status": "verified", "as_of": "2025-07-01"}


def test_plain_multilingual_answer_and_citation_validation():
    class Provider:
        def stream_text(self, *_):
            yield "Les banques appliquent des mesures de vigilance [1]."

    events = list(stream_research(Provider(), "Quelles obligations ?", [], [SOURCE], "fr", "historical"))
    blocks = [event["block"] for event in events if event["type"] == "block"]
    assert events[-1] == {"type": "status", "error": None, "partial": False}
    assert blocks == [{"text": "Les banques appliquent des mesures de vigilance [1].", "citations": ["verified-1"], "kind": "answer"}]
    assert not _validate_answer("Invented article 9 [2]", {"1": "verified-1"})
    assert _validate_answer("## تدابير اليقظة\n\nتنص الفقرة على اليقظة [١].", {"1": "verified-1"})[0]["citations"] == ["verified-1"]
    partial = _validate_answer("مقدمة بلا مصدر.\n\nالإجراء منصوص عليه [1].", {"1": "verified-1"})
    assert len(partial) == 1 and partial[0]["partial"]
    assert response_language("ماذا تقول النصوص؟", "auto") == "ar"
    assert response_language("Quelles obligations de vigilance ?", "auto") == "fr"


def test_validated_paragraph_is_emitted_before_provider_finishes():
    class Provider:
        finished = False

        def stream_text(self, *_):
            yield "Grounded statement [1].\n\n"
            assert self.finished is False
            self.finished = True
            yield "Unsupported addition."

    events = stream_research(Provider(), "Question", [], [SOURCE], "en", "historical")
    first = next(events)
    assert first["type"] == "block" and first["block"]["citations"] == ["verified-1"]
    tail = list(events)
    assert tail[-1] == {"type": "status", "error": None, "partial": True}


def test_one_repair_after_invalid_citation_and_provider_failure():
    class Provider:
        calls = 0

        def stream_text(self, *_):
            yield "Unsupported claim [9]"

        def generate(self, *_):
            self.calls += 1
            return "Evidence is limited [1]."

    provider = Provider()
    events = list(stream_research(provider, "KYC?", [], [SOURCE], "en", "historical"))
    blocks = [event["block"] for event in events if event["type"] == "block"]
    assert events[-1]["error"] is None and provider.calls == 1 and blocks[0]["citations"] == ["verified-1"]

    class Failed:
        def stream_text(self, *_):
            raise RuntimeError("timeout")

        def generate(self, *_):
            raise RuntimeError("timeout")

    events = list(stream_research(Failed(), "KYC?", [], [SOURCE], "en", "historical"))
    blocks = [event["block"] for event in events if event["type"] == "block"]
    assert blocks == [] and events[-1]["error"] == "generation_failed"


def test_bare_article_citation_is_bound_only_to_unique_retrieved_article():
    class Provider:
        def stream_text(self, *_):
            yield "تفرض المادة 16 تدابير يقظة [16]."

    uncertain = SOURCE | {"applicability_status": "uncertain"}
    events = list(stream_research(Provider(), "ما مضمون المادة 16؟", [], [uncertain, SOURCE], "ar", "historical"))
    blocks = [event["block"] for event in events if event["type"] == "block"]
    assert events[-1]["error"] is None
    assert blocks[0]["citations"] == ["verified-1"]
    assert "[2]" in blocks[0]["text"]


def test_greetings_bypass_retrieval_and_unverified_sources_do_not_ground():
    assert greeting("مرحبا") and greeting("bonjour!") and not greeting("Expliquez l'article 16")
    uncertain = SOURCE | {"applicability_status": "uncertain"}
    events = list(stream_research(object(), "KYC?", [], [uncertain], "fr", "contemporary"))
    blocks = [event["block"] for event in events if event["type"] == "block"]
    assert blocks == [] and events[-1]["error"] == "legal_applicability_uncertain"
