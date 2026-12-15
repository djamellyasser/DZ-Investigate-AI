from app.agents.report_localization import localize


class Translator:
    def __init__(self, mutate=None, fail=False):
        self.mutate = mutate
        self.fail = fail

    def ask(self, role, schema, data, instruction):
        assert "Compliance Agent" in role
        if self.fail:
            from app.services.llm.base import LLMError
            raise LLMError("provider_unavailable", "unavailable")
        result = {
            "summary": data["summary"], "profile": data["profile"], "financial": data["financial"],
            "relationships": data["relationships"], "hypothesis_rationales": ["Rationale in English"],
            "hypothesis_missing": ["Obtain record 123"], "conclusion": data["conclusion"],
            "next_steps": data["next_steps"], "citation_titles": {"cite-1": "Regulation 11"},
            "citation_passages": {"cite-1": "Article 11 … obligations."},
            "report_title": data["report_title"], "analyst_observations": data["analyst_observations"],
            "analyst_sections": data["analyst_sections"],
        }
        if self.mutate:
            self.mutate(result)
        return schema.model_validate(result)


def test_english_translation_preserves_original_regulatory_source_and_citations():
    original = {"summary": ["Transaction 11 totaled DZD 123.00."], "profile": [], "financial": [],
        "relationships": [], "hypotheses": [{"hypothesis": "ordinary_customer_activity",
        "rationale": "Possible explanation.", "missing": "Obtain record 123"}], "conclusion": "Requires review.",
        "next_steps": ["Review source 11."], "citations": {"cite-1": {"document_title": "Règlement 11",
        "text": "Article 11 … obligations."}}}
    result = localize(Translator(), original, "en", {"title": "Investigation 11", "observations": "",
                                                       "sections": {}})
    assert result["language"] == "en" and "translation_error" not in result
    assert result["citations"]["cite-1"]["original_document_title"] == "Règlement 11"
    assert result["citations"]["cite-1"]["original_text"] == "Article 11 … obligations."
    assert result["citations"]["cite-1"]["translation_label"] == "Unofficial English translation"
    assert result["citations"]["cite-1"]["translated_document_title"] == "Regulation 11"
    assert result["original_narrative"]["summary"] == original["summary"]


def test_translation_failure_is_explicit_and_keeps_source_text():
    original = {"summary": [], "citations": {"cite-1": {"document_title": "Règlement", "text": "Article …"}}}
    result = localize(Translator(fail=True), original, "en")
    assert result["translation_error"] == "provider_unavailable"
    assert result["citations"]["cite-1"]["text"] == "Article …"


def test_numeric_or_ellipsis_changes_fail_closed():
    original = {"summary": ["Payment reference 123."], "profile": [], "financial": [], "relationships": [],
        "hypotheses": [], "conclusion": "Review.", "next_steps": [], "citations": {}}
    def mutate(result):
        result["summary"] = ["Payment reference 124."]
    localized = localize(Translator(mutate=mutate), original, "fr")
    assert localized["translation_error"] == "invalid_translation"
    assert localized["summary"] == original["summary"]
