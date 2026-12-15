"""Translate generated report prose while retaining source evidence verbatim."""
from pydantic import BaseModel, ConfigDict
import re

from app.services.llm.base import LLMError


class LocalizedReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: list[str]
    profile: list[str]
    financial: list[str]
    relationships: list[str]
    hypothesis_rationales: list[str]
    hypothesis_missing: list[str]
    conclusion: str
    next_steps: list[str]
    citation_titles: dict[str, str]
    citation_passages: dict[str, str]
    report_title: str
    analyst_observations: str
    analyst_sections: dict[str, str]


def localize(run, analysis, language="en", metadata=None):
    if language not in {"en", "fr"}:
        raise ValueError("Unsupported report language.")
    original = analysis.get("original_narrative", analysis)
    original_metadata = analysis.get("original_report_metadata", metadata or {})
    output = analysis.copy()
    citation_data = analysis.get("original_citations") or {
        identifier: {"title": values.get("original_document_title", values.get("document_title", "")),
                    "passage": values.get("original_text", values.get("text", ""))}
        for identifier, values in analysis.get("citations", {}).items()}
    for key in ("summary", "profile", "financial", "relationships", "hypotheses", "conclusion", "next_steps"):
        output[key] = original.get(key, analysis.get(key))
    if language == "en" and not citation_data and not metadata:
        output["language"] = language
        output["original_narrative"] = {key: original.get(key) for key in
            ("summary", "profile", "financial", "relationships", "hypotheses", "conclusion", "next_steps")}
        output["original_citations"] = citation_data
        output.pop("translation_error", None)
        return output
    try:
        translated = run.ask(
            f"Compliance Agent and Report Writer Agent — {language.upper()} report translation", LocalizedReport,
            {"summary": original.get("summary", []), "profile": original.get("profile", []),
             "financial": original.get("financial", []), "relationships": original.get("relationships", []),
             "hypothesis_rationales": [item.get("rationale", "") for item in original.get("hypotheses", [])],
             "hypothesis_missing": [item.get("missing", "") for item in original.get("hypotheses", [])],
             "conclusion": original.get("conclusion", ""), "next_steps": original.get("next_steps", []),
             "regulatory_sources": citation_data,
             "report_title": original_metadata.get("title", ""),
             "analyst_observations": original_metadata.get("observations", ""),
             "analyst_sections": original_metadata.get("sections", {})},
            f"Translate every supplied report narrative and regulatory document title and retrieved passage into professional "
            f"{'English' if language == 'en' else 'French'}. Preserve legal meaning, all numbers, dates, identifiers, uncertainty, qualifications, "
            "and every existing ellipsis exactly. Do not add, infer, extend, or omit legal meaning. Translate only supplied text. "
            "Keep all list lengths and order unchanged and return translation maps keyed by the exact supplied citation IDs.")
        lists = ("summary", "profile", "financial", "relationships", "next_steps")
        if any(len(getattr(translated, key)) != len(original.get(key, [])) for key in lists):
            raise ValueError("Translation changed report structure.")
        hypotheses = original.get("hypotheses", [])
        if len(translated.hypothesis_rationales) != len(hypotheses) or len(translated.hypothesis_missing) != len(hypotheses):
            raise ValueError("Translation changed hypothesis structure.")
        if set(translated.citation_titles) != set(citation_data) or set(translated.citation_passages) != set(citation_data):
            raise ValueError("Translation changed regulatory citation references.")
        if set(translated.analyst_sections) != set(original_metadata.get("sections", {})):
            raise ValueError("Translation changed analyst section references.")
        def protected(value):
            return re.findall(r"\.\.\.|…|[A-Za-z]*\d[\w./:-]*", value)
        pairs = [(src, dst) for key in lists for src, dst in zip(original.get(key, []), getattr(translated, key), strict=True)]
        pairs += [(src.get("rationale", ""), dst) for src, dst in zip(hypotheses, translated.hypothesis_rationales, strict=True)]
        pairs += [(src.get("missing", ""), dst) for src, dst in zip(hypotheses, translated.hypothesis_missing, strict=True)]
        pairs += [(citation_data[key]["title"], translated.citation_titles[key]) for key in citation_data]
        pairs += [(citation_data[key]["passage"], translated.citation_passages[key]) for key in citation_data]
        pairs += [(original.get("conclusion", ""), translated.conclusion),
                  *zip(original.get("next_steps", []), translated.next_steps, strict=True),
                  (original_metadata.get("title", ""), translated.report_title),
                  (original_metadata.get("observations", ""), translated.analyst_observations)]
        pairs += [(value, translated.analyst_sections[key]) for key, value in original_metadata.get("sections", {}).items()]
        if any(protected(source) != protected(target) for source, target in pairs):
            raise ValueError("Translation changed a numeric value, identifier, or source ellipsis.")
        for key in lists:
            output[key] = getattr(translated, key)
        output["hypotheses"] = [dict(item, rationale=rationale, missing=missing)
                                for item, rationale, missing in zip(hypotheses, translated.hypothesis_rationales,
                                                                     translated.hypothesis_missing, strict=True)]
        output["conclusion"] = translated.conclusion
        output["next_steps"] = translated.next_steps
        output["original_narrative"] = {key: original.get(key) for key in lists + ("hypotheses", "conclusion")}
        output["original_citations"] = citation_data
        output["original_report_metadata"] = original_metadata
        output["report_metadata"] = {"title": translated.report_title,
            "observations": translated.analyst_observations, "sections": translated.analyst_sections}
        output["citations"] = {identifier: {
            **analysis.get("citations", {}).get(identifier, {}),
            "original_document_title": citation_data[identifier]["title"],
            "original_text": citation_data[identifier]["passage"],
            "translated_document_title": translated.citation_titles[identifier],
            "translated_text": translated.citation_passages[identifier],
            "translation_label": "Unofficial English translation" if language == "en" else "Traduction française non officielle",
        } for identifier in citation_data}
        output["language"] = language
        output.pop("translation_error", None)
    except (LLMError, ValueError) as exc:
        output["language"] = language
        output["translation_error"] = getattr(exc, "code", "invalid_translation")
    return output
