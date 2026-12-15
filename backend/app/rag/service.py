"""Rank restricted corpus passages and verify their original source bytes."""
from dataclasses import dataclass
from datetime import date
import re

from sqlalchemy import text

from app.rag.acquisition import validate_pdf
from app.rag.config import ROOT, official_url
from app.rag.embeddings import configuration_hash, encode
from app.rag.indexer import digest
from app.storage.objects import ObjectStorageError, read_bytes
from app.rag.text_processing import SYNONYMS, article_number, normalize

QUERY_EXPANSIONS = (
    (("kyc", "customer due diligence", "know your customer", "connaissance du client", "connaissance clientele",
      "connaissance clientèle", "معرفة العميل", "معرفه العميل", "معرفة الزبون", "معرفة العملاء"),
     "kyc customer client clientele connaissance vigilance due diligence identité identification identity documents "
     "verification vérifier personne physique morale bénéficiaire effectif justificatif officiel "
     "العميل العملاء الزبون الزبائن معرفة هوية وثائق التعرف اليقظة التحقق شخص طبيعي معنوي المستفيد الحقيقي"),
    (("vigilance", "due diligence", "تدابير اليقظة", "واجب اليقظة", "اليقظة تجاه العملاء"),
     "vigilance mesures obligations surveillance continue opérations risque client vigilance renforcée "
     "اليقظة تدابير واجب مراقبة مستمرة العمليات مخاطر العميل"),
    (("documents nécessaires", "documents necessaires", "documents sont necessaires", "required documents", "identity documents", "وثائق العميل",
      "وثائق معرفة العميل", "documents d'identité"),
     "documents identité identification client justificatif identité registre commerce bénéficiaire effectif "
     "وثائق الهوية بطاقة تعريف سجل تجاري المستفيد الحقيقي"),
)


@dataclass(frozen=True)
class ResearchContext:
    """Created by separately authorized internal application code."""
    research_date: date
    identity: str

    def __post_init__(self):
        if not self.identity.strip() or type(self.research_date) is not date:
            raise ValueError("Contemporary research requires an identity and explicit date")


def search(repo, query, day, settings, *, language=None, document_type=None, article=None, top_k=5,
           strategy="hybrid", model=None, research=None):
    if not 1 <= top_k <= 10 or strategy not in {"lexical", "hybrid", "dense"}:
        raise ValueError("Unsupported regulatory retrieval limits")
    day = research.research_date if research else day
    normalized = re.sub(r"(?<=\d)\s*[-–−]\s*(?=\d)", "-", normalize(query))
    doc_match = re.search(r"(?<!\d)(\d{2}-\d{2,4})(?!\d)", normalized)
    article_match = re.search(r"(?:\barticle\s+|\bart\.?\s+|الماده\s+)(premier|الاول[ىي]|\d+(?:er)?(?:\s+(?:bis|ter|مكرر)(?:\s+\d+)?)?)", normalized)
    # normalize retains the Arabic ta marbuta.
    if article_match is None:
        article_match = re.search(r"المادة\s+(الاول[ىي]|\d+(?:\s+مكرر(?:\s+\d+)?)?)", normalized)
    explicit = normalize(article) if article is not None else None
    if explicit is not None:
        explicit = re.sub(r"^(?:art(?:icle)?\.?|المادة|الماده)\s*", "", explicit)
    reference = article_number(explicit or article_match[1]) if explicit or article_match else None
    words = re.findall(r"[^\W_]+", normalized, re.UNICODE)
    terms = [word for word in words if len(word) > 2 and word not in
             {"les","des","une","dans","quels","sont","pour","quelle","quelles","comment","التي","على","الذي"}]
    for aliases in SYNONYMS:
        if any(alias in normalized for alias in ("kyc", "connaissance", "معرفة", "vigilance", "اليقظة", "blanchiment", "تبييض")
               if alias in aliases):
            terms.extend(aliases.split())
    for phrases, expansion in QUERY_EXPANSIONS:
        if any(normalize(phrase) in normalized for phrase in phrases):
            terms.extend(re.findall(r"[^\W_]+", normalize(expansion), re.UNICODE))
    limitations = ["Historical applicability is limited to reviewed dates and mapped provisions. The initial date rule is scoped to Alger.",
                   "Retrieved passages support research. Institution-specific applicability and legal interpretation require qualified review."]
    if research:
        limitations.append("Contemporary research includes uncertain and contextual sources. Keep these findings separate from historical evidence.")
    vector = None
    if strategy != "lexical":
        if model is None:
            limitations.append("BGE-M3 is unavailable in this process. Semantic ranking was skipped.")
            if strategy == "dense":
                return [], limitations
        else:
            vector = encode(model, [normalized], settings)[0]
    rows = repo.execute(text("""
        SELECT * FROM regulatory_read.rank_passages(:day,:research,:query,:lang,:dtype,:doc,:article,
             :vector,:config,:lexical_limit,:dense_limit,:rrf)
    """), dict(day=day, research=research is not None, query=" OR ".join(dict.fromkeys(terms[:80])),
               lang=language, dtype=document_type, doc=doc_match[1] if doc_match else None, article=reference,
               vector=vector, config=configuration_hash(settings),
               lexical_limit=settings.lexical_candidates if strategy != "dense" else 0,
               dense_limit=settings.semantic_candidates if vector else 0, rrf=settings.rrf_k)).scalars()
    seen, passages = set(), []
    for row in rows:
        identity = (row["document_id"], row["article_number"] or row["content_hash"])
        if identity in seen:
            continue
        seen.add(identity)
        row["as_of"] = day.isoformat()
        row["applicability_scope"] = ("Alger publication-date basis; institution coverage requires review"
                                      if row["applicability_status"] == "verified" else "Uncertain or contextual")
        row["mode"] = "contemporary" if research else "historical"
        row["retrieval_method"] = ("hybrid" if row["semantic_score"] is not None and row["lexical_score"] is not None
                                   else "dense" if row["semantic_score"] is not None else "lexical")
        passages.append(row)
        if len(passages) == top_k:
            break
    if vector and not any(row["semantic_score"] is not None for row in passages):
        limitations.append("No eligible indexed semantic match was returned for this model configuration.")
    return passages, limitations


def verify(repo, chunk_id, day, *, expected=None, raw=None, research=None, include_passage=False):
    row = repo.scalar("SELECT regulatory_read.citation_at(:id,:day,:research)",
                      id=chunk_id, day=research.research_date if research else day, research=research is not None)
    if row is None:
        return "unavailable_at_cutoff", None
    original = row["text"]
    if (digest(original) != row["content_hash"] or
            "\n".join(line for _, line in row["page_fragments"]) != original or
            row["pdf_pages"] != [row["page_fragments"][0][0], row["page_fragments"][-1][0]]):
        return "contradicted", None
    official_url(row["source_url"])
    name = row["file_path"]
    if not re.fullmatch(r"[a-z0-9-]+\.pdf", name):
        return "contradicted", None
    path = (raw or ROOT / "data/regulatory/raw") / name
    try:
        pdf_bytes = read_bytes(f"regulatory/raw/{name}", local_path=path)
    except ObjectStorageError:
        return "not_verifiable", None
    try:
        validate_pdf(pdf_bytes, row["source_sha256"])
        import pymupdf
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            texts = {number: pdf[number - 1].get_text() for number in
                     {number for number, _ in row["page_fragments"]}}
        if any(fragment.strip() not in texts[number] for number, fragment in row["page_fragments"]):
            return "contradicted", None
    except (ValueError, IndexError, RuntimeError):
        return "contradicted", None
    keys = ("document_id", "version_id", "document_number", "article_number", "chunk_id",
            "pdf_pages", "printed_pages", "source_url", "source_sha256", "content_hash", "applicability_status",
            "publication_date", "effective_from", "effective_until")
    citation = {key: row[key] for key in keys}
    citation["as_of"] = (research.research_date if research else day).isoformat()
    citation["amendments"] = row["amendments"]
    if expected is not None:
        if not isinstance(expected, dict) or not expected or set(expected) - (set(keys) | {"as_of", "text"}):
            return "not_verifiable", citation
        if any((original if key == "text" else citation[key]) != value for key, value in expected.items()):
            return "contradicted", citation
    if include_passage:
        citation.update(document_title=row.get("document_title"), text=original)
    return "verified", citation
