"""Atomic, append-only ingestion with incremental dense embedding backfill."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from time import perf_counter
from uuid import uuid4

from sqlalchemy import select, text

from app.models import regulatory as db
from app.rag.acquisition import validate_pdf
from app.rag.embeddings import DIMENSION, MODEL, configuration_hash, encode
from app.rag.pdf_extractor import extract
from app.rag.text_processing import chunks, normalize, parse


def digest(value):
    return sha256(value.encode()).hexdigest()


def ingest(engine, entries, raw, settings, model=None):
    started = datetime.now(timezone.utc)
    metrics = Counter()
    processing = digest(f"legal-structure-v1:{settings.target_tokens}:{settings.overlap_tokens}:{settings.enable_ocr}:"
                        f"{settings.revision if model else 'lexical-word-budget'}")
    model_hash = configuration_hash(settings)
    count = (lambda s: len(model.tokenizer.encode(s, add_special_tokens=False))) if model else (lambda s: len(s.split()))
    # Materialize explicit registry entries only. No recursive file discovery.
    entries = list(entries)
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('dz-regulatory-ingestion'))"))
        for source, manifest in entries:
            path = raw / source.local_file_path
            if path.is_symlink():
                raise ValueError("Symlinked source storage is prohibited")
            pdf_hash = validate_pdf(path.read_bytes(), source.sha256 or manifest["sha256"])
            if pdf_hash != manifest["sha256"] or manifest["source_url"] != source.source_url:
                raise ValueError("Regulatory manifest mismatch")
            doc_id = source.document_id
            version_id = "regv-" + digest(f"{source.source_id}:{pdf_hash}:{processing}")[:40]
            version_metadata = dict(document_id=doc_id, source_id=source.source_id, language=source.language,
                signature_date=source.signature_date, publication_date=source.publication_date,
                effective_from=source.effective_date, effective_until=source.expiration_date,
                legal_status=source.legal_status, verification_status=source.verification_status,
                source_url=source.source_url, final_url=manifest["final_url"], file_path=source.local_file_path,
                sha256=pdf_hash, acquired_at=datetime.fromisoformat(manifest["acquired_at"]),
                processing_hash=processing, metadata_basis=source.metadata_basis)
            existing_version = conn.execute(select(db.versions).where(
                db.versions.c.version_id == version_id)).mappings().first()
            if existing_version is not None and any(existing_version[key] != value for key,value in version_metadata.items()):
                raise ValueError(f"Conflicting official metadata for {source.source_id}; register a reviewed edition")
            if existing_version is None:
                identity = dict(document_id=doc_id, number=source.document_number, title=source.document_title,
                                authority=source.issuing_authority, document_type=source.document_type,
                                jurisdiction=source.jurisdiction, category=source.authority_category)
                existing = conn.execute(select(db.documents).where(db.documents.c.document_id == doc_id)).mappings().first()
                if existing is None:
                    conn.execute(db.documents.insert().values(**identity))
                elif dict(existing) != identity:
                    raise ValueError(f"Conflicting canonical metadata for {doc_id}")
                conn.execute(db.versions.insert().values(version_id=version_id, **version_metadata))
                clock = perf_counter()
                pages = list(extract(path, source, ocr=settings.enable_ocr))
                metrics["extraction_seconds"] += perf_counter() - clock
                conn.execute(db.pages.insert(), [
                    dict(page_id=f"{version_id}-{p.number}", version_id=version_id, pdf_page=p.number,
                         printed_page=p.printed, original_text=p.original, normalized_text=normalize(p.original),
                         method=p.method, quality=p.quality, coordinates=p.coordinates) for p in pages])
                metrics["new_versions"] += 1
                metrics["new_pages"] += len(pages)
                metrics["pages_flagged"] += sum(p.quality != "usable" for p in pages)
                clock = perf_counter()
                article_rows, chunk_rows = [], []
                for index, passage in enumerate(parse(pages, include_unstructured=source.authority_category != "binding")):
                    article_id = None
                    if passage.article:
                        article_id = f"{version_id}-a{index}"
                        article_rows.append(dict(article_id=article_id, version_id=version_id, number=passage.article,
                            structure=passage.heading, original_text="\n".join(line for _, line in passage.lines),
                            start_page=passage.lines[0][0], end_page=passage.lines[-1][0]))
                    for group in chunks(passage, count, settings.target_tokens, settings.overlap_tokens):
                        original = "\n".join(line for _, line in group)
                        normalized = normalize(original)
                        if not normalized:
                            continue
                        chunk_index = len(chunk_rows)
                        chunk_rows.append(dict(chunk_id=f"{version_id}-c{chunk_index}", article_id=article_id,
                            version_id=version_id, chunk_index=chunk_index, original_text=original,
                            normalized_text=normalized, token_count=count(normalized), start_page=group[0][0],
                            end_page=group[-1][0], content_hash=digest(original), page_fragments=group))
                if article_rows:
                    conn.execute(db.articles.insert(), article_rows)
                if chunk_rows:
                    conn.execute(db.chunks.insert(), chunk_rows)
                metrics["parsing_seconds"] += perf_counter() - clock
                metrics["new_articles"] += len(article_rows)
                metrics["new_chunks"] += len(chunk_rows)
            if model:
                missing = conn.execute(select(db.chunks.c.chunk_id, db.chunks.c.normalized_text)
                    .where(db.chunks.c.version_id == version_id,
                           ~select(db.embeddings.c.embedding_id).where(
                               db.embeddings.c.chunk_id == db.chunks.c.chunk_id,
                               db.embeddings.c.configuration_hash == model_hash).exists())
                    .order_by(db.chunks.c.chunk_index)).all()
                for offset in range(0, len(missing), settings.batch_size):
                    batch = missing[offset:offset + settings.batch_size]
                    clock = perf_counter()
                    vectors = encode(model, [r.normalized_text for r in batch], settings)
                    metrics["embedding_seconds"] += perf_counter() - clock
                    conn.execute(text("""
                        INSERT INTO regulatory.embeddings
                          (embedding_id,chunk_id,model,revision,dimension,vector,configuration_hash)
                        VALUES (:id,:chunk,:model,:revision,:dimension,CAST(:vector AS vector),:config)
                    """), [dict(id="rege-" + digest(r.chunk_id + model_hash), chunk=r.chunk_id,
                                model=MODEL, revision=settings.revision, dimension=DIMENSION,
                                vector=vector, config=model_hash) for r, vector in zip(batch, vectors, strict=True)])
                    metrics["new_embeddings"] += len(batch)
        for source, manifest in entries:
            version_id = "regv-" + digest(f"{source.source_id}:{manifest['sha256']}:{processing}")[:40]
            for relationship in source.amendment_relationships:
                data = relationship.model_dump()
                identifier = "rega-" + digest(version_id + json.dumps(data, default=str, sort_keys=True))
                if not conn.execute(select(db.amendments.c.amendment_id).where(
                        db.amendments.c.amendment_id == identifier)).scalar():
                    conn.execute(db.amendments.insert().values(amendment_id=identifier, version_id=version_id, **data))
        conn.execute(db.runs.insert().values(run_id=uuid4().hex, configuration_hash=processing,
            started_at=started, completed_at=datetime.now(timezone.utc), status="completed", metrics=dict(metrics)))
    return dict(metrics)
