"""Phase 6 acquisition, indexing, evaluation and read-only alert demonstrations."""
import argparse
from collections import defaultdict
from datetime import date
import json
from math import log2
import platform
from statistics import mean, median
from time import perf_counter

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import build_engine
from app.rag.acquisition import acquire
from app.rag.config import ROOT, settings, sources
from app.rag.embeddings import encoder
from app.rag.indexer import ingest
from app.rag.service import search, verify
from app.repositories.toolkit import ToolkitRepository, connect, toolkit_engines
from app.tools.demo import setup

def peak_rss_kib():
    try:
        import resource
    except ImportError:
        return None
    size = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return size // 1024 if platform.system() == "Darwin" else size


DATA = ROOT / "data/regulatory"
ALERTS = {
    "DZ-ALT-04ccce8fbb7cfa1b39d04dc6": ("Surveillance des transactions inhabituelles 24-03", "fr"),
    "DZ-ALT-0cce08360b8cf2376992084e": ("Traitement des réclamations de la clientèle 25-03", "fr"),
    "DZ-ALT-09aef5e15f6d622d471b242f": ("فحص العمليات غير الاعتيادية والمستندات 24-03", "ar"),
}


def report(name, data):
    path = DATA / "reports" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n")


def acquire_sources(download):
    entries, errors = [], {}
    raw, manifests = DATA / "raw", DATA / "manifests"
    for item in sources():
        if item.verification_status != "verified":
            errors[item.source_id] = "Source metadata awaits review."
            continue
        if not download and not (raw / item.local_file_path).exists():
            errors[item.source_id] = "Official PDF is absent."
            continue
        try:
            entries.append((item, acquire(item, raw, manifests)))
        except Exception as exc:
            errors[item.source_id] = f"{type(exc).__name__}: {exc}"
    return entries, errors


def evaluate(repo, policy, model, split):
    path = ROOT / "evaluation/regulatory" / split / "questions.json"
    cases = json.loads(path.read_text())
    results = {}
    for strategy in ("lexical", "dense", "hybrid"):
        if strategy != "lexical" and model is None:
            results[strategy] = {"status": "unavailable"}
            continue
        groups = defaultdict(list)
        for case in cases:
            day = date.fromisoformat(case["authorized_cutoff"])
            clock = perf_counter()
            rows, _ = search(repo, case["query"], day, policy, language=case["language"], top_k=5,
                             strategy=strategy, model=model if strategy != "lexical" else None)
            elapsed = (perf_counter() - clock) * 1000
            relevant = set(case["expected_article_ids"])
            ranked = [f"{row['document_id']}:{row['article_number']}" in relevant for row in rows]
            hits = [i for i, item in enumerate(ranked, 1) if item]
            applicable = all(row["effective_from"] and row["effective_from"] <= day.isoformat() for row in rows)
            valid = sum(verify(repo, row["chunk_id"], day)[0] == "verified" for row in rows)
            metrics = dict(latency_ms=elapsed, temporal_pass=int(applicable), citation_query_valid=int(valid == len(rows)),
                           citations_returned=len(rows), citations_verified=valid)
            if case["answerability"] == "answerable":
                metrics.update({f"recall@{k}": sum(ranked[:k])/len(relevant) for k in (1,3,5)})
                metrics.update({"precision@5": sum(ranked)/5, "hit_rate@5": int(bool(hits)),
                    "mrr": 1/hits[0] if hits else 0,
                    "ndcg@5": sum(1/log2(i+1) for i in hits)/sum(1/log2(i+1) for i in range(1,min(5,len(relevant))+1))})
                if case["category"] == "exact":
                    metrics["exact_article_top1"] = int(bool(ranked) and ranked[0])
            else:
                metrics["abstention"] = int(not rows)
            for group in ("all",case["language"],case["category"]):
                groups[group].append(metrics)
        results[strategy] = {group: {"questions": len(rows),
            "citation_reference_validity": {"mean": (sum(row["citations_verified"] for row in rows)
                / max(1,sum(row["citations_returned"] for row in rows))),
                "denominator": sum(row["citations_returned"] for row in rows)}, **{
            key: {"mean": mean(row[key] for row in rows if key in row),
                  "denominator": sum(key in row for row in rows)}
            for key in sorted(set().union(*(row.keys() for row in rows)))}} for group, rows in groups.items()}
    return {"split":split,"annotation_quality":"provisional source-derived annotations", "strategies":results}


def check_and_demonstrate(reader, writer, policy, model, *, demos):
    registry, _, before = setup(reader, writer)
    registry.regulatory_model = model
    output = []
    queries = ALERTS.items() if demos else list(ALERTS.items())[:1]
    with connect(reader) as connection:
        repo = ToolkitRepository(connection)
        day = date(2025,6,30)
        for query in ("25-14 article 1", "04-2026 article 1"):
            rows, _ = search(repo, query, day, policy, strategy="lexical")
            if rows:
                raise ValueError("Post-cutoff regulation leaked into historical results")
        if not search(repo, "24-03 article 24", day, policy, language="fr", strategy="lexical")[0]:
            raise ValueError("Expected verified, historical exact article is absent")
    for alert, (query, language) in queries:
        ctx = registry.establish(alert, identity="phase6-readonly-demo", include_owned=True)
        loaded = registry.execute("get_alert", {"alert_id": alert}, ctx)
        if loaded.status not in {"success", "partial"} or loaded.data["alert"]["alert_id"] != alert:
            raise ValueError("Persisted demonstration alert is unavailable")
        result = registry.execute("search_regulations", {"query": query, "language": language, "top_k": 3}, ctx)
        if result.status not in {"success", "no_data"}:
            raise ValueError(f"Regulatory tool failed: {result.error}")
        verified = []
        for ref in result.source_references:
            outcome = registry.execute("verify_evidence", {"claim_type": "regulatory_citation",
                "source_references": [ref.model_dump(mode="json")]}, ctx)
            if not outcome.data or outcome.data["verification_status"] != "verified":
                raise ValueError(f"Demonstration citation failed: {outcome.data or outcome.error}")
            verified.append(outcome.data["retrieved_value"])
        output.append(dict(alert_id=alert, research_question=query, cutoff=ctx.safe_day, status=result.status,
                           elapsed_ms=result.metadata.execution_time_ms, passages=result.data["passages"],
                           verified_citations=verified, limitations=result.limitations))
    _, _, after = setup(reader, writer)
    if after != before or after["difference_centimes"] != 0:
        raise ValueError("Operational preservation check failed")
    return {"alerts":output,"preservation":after,"future_exclusions":["25-14","04-2026"],
            "tool_count":len(registry.catalog()),"available_tools":sum(tool["available"] for tool in registry.catalog())}


def benchmark(repo, policy, model):
    result = {}
    day = date(2025,6,30)
    for strategy in ("lexical","dense","hybrid","citation"):
        if strategy in {"dense","hybrid"} and model is None:
            result[strategy] = {"status":"unavailable"}
            continue
        rows, _ = search(repo,"24-03 article 24",day,policy,language="fr",strategy="lexical")
        times = []
        for _ in range(5):
            started = perf_counter()
            if strategy == "citation":
                verify(repo, rows[0]["chunk_id"],day)
            else:
                search(repo,"surveillance transactions inhabituelles",day,policy,language="fr",
                       strategy=strategy,model=model)
            times.append((perf_counter()-started)*1000)
        result[strategy] = {"min_ms":min(times),"median_ms":median(times),"p95_sample_ms":max(times),"repetitions":5}
    return result


def catalog(engine):
    with engine.connect() as conn:
        counts = dict(conn.execute(text("""
            SELECT 'documents',count(*) FROM regulatory.documents UNION ALL
            SELECT 'versions',count(*) FROM regulatory.versions UNION ALL
            SELECT 'french',count(*) FROM regulatory.versions WHERE language='fr' UNION ALL
            SELECT 'arabic',count(*) FROM regulatory.versions WHERE language='ar' UNION ALL
            SELECT 'english',count(*) FROM regulatory.versions WHERE language='en' UNION ALL
            SELECT 'pages',count(*) FROM regulatory.pages UNION ALL
            SELECT 'pages_flagged',count(*) FROM regulatory.pages WHERE quality<>'usable' UNION ALL
            SELECT 'articles',count(*) FROM regulatory.articles UNION ALL
            SELECT 'chunks',count(*) FROM regulatory.chunks UNION ALL
            SELECT 'embeddings',count(*) FROM regulatory.embeddings UNION ALL
            SELECT 'storage_bytes',sum(pg_total_relation_size(c.oid))::bigint
              FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
              WHERE n.nspname='regulatory' AND c.relkind='r'
        """)).all())
    return counts


def main(command):
    parser = argparse.ArgumentParser()
    parser.add_argument("--lexical-only", action="store_true")
    parser.add_argument("--fetch-model", action="store_true")
    parser.add_argument("--split", choices=("development","held_out"), default="held_out")
    args = parser.parse_args()
    if command == "download":
        entries, errors = acquire_sources(True)
        report("acquisition", {"available":[item.source_id for item,_ in entries],"unavailable":errors})
        print(f"Available PDFs {len(entries)}. Unavailable sources {len(errors)}.")
        if not entries:
            raise SystemExit(1)
        return
    policy = settings()
    model, model_error = None, None
    if not args.lexical_only:
        try:
            model = encoder(policy,local_only=not args.fetch_model)
        except Exception as exc:
            model_error = type(exc).__name__
    engine = build_engine(get_settings())
    reader, writer = toolkit_engines()
    try:
        with engine.connect() as conn:
            if conn.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() not in {"0009_regulatory_rag", "0010_portal", "0011_regulatory_chat", "0012_case_execution_controls", "0013_investigation_indexes", "0014_report_language"}:
                raise ValueError("Apply Alembic revision 0009_regulatory_rag before running Phase 6")
        if command in ("run","ingest"):
            entries, errors = acquire_sources(command == "run")
            if not entries:
                raise ValueError("No verified official PDFs available")
            metrics = ingest(engine, entries, DATA / "raw", policy, model)
            statistics = catalog(engine)
            data = {"model_revision":policy.revision,"embedding_dimension":1024 if model is not None else None,
                    "model_status":"available" if model is not None else "unavailable",
                    "model_error":model_error,"unavailable_sources":errors,"counts":statistics,
                    "ingestion":metrics,"platform":platform.platform(),
                    "peak_rss_kib":peak_rss_kib()}
            if command == "run":
                replay = ingest(engine, entries, DATA / "raw", policy, model)
                if any(value for key,value in replay.items() if key.startswith("new_")):
                    raise ValueError("Regulatory ingest replay inserted corpus records")
                data["idempotent"] = True
            report("ingestion",data)
            print(json.dumps(data, default=str))
        if command in ("run","validate"):
            data = check_and_demonstrate(reader,writer,policy,model,demos=True)
            report("validation",data)
            print("Regulatory demonstrations:", [(row["status"],len(row["verified_citations"])) for row in data["alerts"]])
        if command in ("run","benchmark","evaluate"):
            with connect(reader) as connection:
                repo = ToolkitRepository(connection)
                if command != "evaluate":
                    report("benchmark",benchmark(repo,policy,model))
                if command != "benchmark":
                    report(f"evaluation-{args.split}",evaluate(repo,policy,model,args.split))
    finally:
        for item in (engine,reader,writer):
            item.dispose()
