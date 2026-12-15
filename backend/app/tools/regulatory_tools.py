from app.rag.config import settings
from app.rag.service import search, verify
from app.tools.base import Answer
from app.tools.exceptions import ToolError
from app.tools.schemas import ClaimOut, Passage, RegulationOut, Source


def regulatory_source(chunk_id, ctx):
    return Source(source_type="regulatory_article", source_system="DZ-Regulatory",
                  record_id=chunk_id, availability_cutoff=ctx.as_of)


def search_regulations(repo, args, ctx, registry):
    policy = settings()
    if args.top_k > 10:
        raise ToolError("invalid_input", "regulatory_top_k", "Return at most ten regulatory passages.")
    # Runtime retrieval uses only an explicitly preloaded model. Never download or initialize it on a tool call.
    model = getattr(registry, "regulatory_model", None)
    rows, limitations = search(repo, args.query, ctx.safe_day, policy, language=args.language,
                               document_type=args.document_type, article=args.article_reference,
                               top_k=args.top_k, model=model)
    passages = [Passage(passage=row["text"], document_title=row["document_title"], article_number=row["article_number"],
                 publication_date=row["publication_date"], source_url=row["source_url"],
                 page_reference=f"{row['pdf_pages'][0]}–{row['pdf_pages'][1]}",
                 retrieval_metadata={key: value for key, value in row.items() if key != "text"}) for row in rows]
    return Answer(RegulationOut(passages=passages), [regulatory_source(row["chunk_id"], ctx) for row in rows],
                  limitations=limitations, status="success" if rows else "no_data", count=len(rows))


def verify_regulatory(repo, args, ctx):
    ref, = args.source_references if len(args.source_references) == 1 else (None,)
    if (ref is None or ref.source_type != "regulatory_article" or ref.source_system != "DZ-Regulatory"
            or (ref.availability_cutoff and ref.availability_cutoff > ctx.as_of)):
        raise ToolError("invalid_input", "regulatory_reference", "Supply one regulatory chunk reference at the authorized cutoff.")
    state, actual = verify(repo, ref.record_id, ctx.safe_day, expected=args.claimed_value, include_passage=True)
    confirmed = [regulatory_source(ref.record_id, ctx)] if state == "verified" else []
    limitations = ["This verifies citation provenance and passage integrity. Legal interpretations are outside this claim type."]
    return Answer(ClaimOut(verification_status=state, claimed_value=args.claimed_value, retrieved_value=actual,
                  verified_source_references=confirmed, contradictions=["Citation metadata or integrity mismatch."] if state == "contradicted" else [],
                  missing_references=[ref] if state == "unavailable_at_cutoff" else [],
                  historical_availability={ref.record_id: state}, method="official PDF SHA-256 and eligible indexed passage",
                  limitations=limitations), confirmed, limitations)
