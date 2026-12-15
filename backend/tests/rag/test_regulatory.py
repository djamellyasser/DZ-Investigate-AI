from datetime import date
from hashlib import sha256
import os
from uuid import uuid4

from alembic import command
import httpx
from pydantic import SecretStr, ValidationError
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.data_pipeline.database.commands import alembic_configuration
from app.db.session import build_engine
from app.rag.acquisition import acquire, validate_pdf
from app.rag.config import Settings, Source, official_url
from app.rag.indexer import ingest
from app.rag.pdf_extractor import extract
from app.rag.service import search, verify
from app.rag.text_processing import Page, article_number, chunks, normalize, parse
from app.repositories.toolkit import ToolkitRepository, connect

POLICY = Settings(revision="0"*40)
JUNE = date(2025,6,30)


def fixture_source(source_id="fixture-24-03-fr", doc="24-03", **extra):
    data = dict(source_id=source_id, document_id="fixture-"+doc,
                document_title="TEST FIXTURE — NON OFFICIAL", document_number=doc,
                issuing_authority="Test fixture", document_type="banking_regulation",
                authority_category="binding", language="fr", source_url="https://www.joradp.dz/fixture.pdf",
                signature_date="2024-08-01", publication_date="2024-08-22", effective_date="2024-08-24",
                legal_status="verified", verification_status="verified", local_file_path=source_id+".pdf",
                metadata_basis="Disposable integration fixture")
    return Source.model_validate(data | extra)


def test_registry_and_acquisition(tmp_path):
    for url in ("https://joradp.dz.invalid/x", "http://joradp.dz", "https://joradp.dz@bad.invalid", "https://joradp.dz:444"):
        with pytest.raises(ValueError):
            official_url(url)
    with pytest.raises(ValidationError):
        fixture_source(local_file_path="../test.pdf")
    with pytest.raises(ValidationError):
        fixture_source(effective_date=None)
    with pytest.raises(ValueError):
        validate_pdf(b"<html>")
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(302, headers={"Location":"https://unapproved.invalid/test.pdf"})))
    with client, pytest.raises(ValueError, match="Unapproved"):
        acquire(fixture_source(), tmp_path, tmp_path, client)


def test_multilingual_articles_keep_original_and_pages():
    assert normalize("Établissement إِلـى ٢۳") == "etablissement الى 23"
    assert article_number("١٠ مكرر ٢") == "10 bis 2"
    pages = [Page(4, None,"CHAPITRE I\nArticle 1er. — Première règle.\nTexte.", "embedded","usable",[]),
             Page(5,None,"Suite officielle.\nArt. 10 bis 2. — Deuxième.\nالمادة ٣ : نص","embedded","usable",[])]
    passages = list(parse(pages))
    assert [p.article for p in passages] == ["1","10 bis 2","3"]
    assert passages[0].lines[-1][0] == 5
    assert list(chunks(passages[0],lambda s:len(s.split()),450,60))[0][0][1].startswith("Article 1er.")


@pytest.mark.parametrize(("question", "expected"), [
    ("ماذا تقول النصوص عن تدابير اليقظة تجاه العملاء؟", "vigilance"),
    ("ما هي إجراءات معرفة العميل KYC؟", "verification"),
    ("Quelles sont les obligations de vigilance des banques algériennes ?", "surveillance"),
    ("Expliquez l'article 16 du règlement 24-03.", "24-03"),
    ("What are the customer due diligence requirements?", "connaissance"),
    ("Quels documents sont nécessaires pour connaître un client ?", "identite"),
])
def test_multilingual_query_expansion(question, expected):
    class Result:
        def scalars(self):
            return []

    class Repo:
        params = None

        def execute(self, _query, params):
            self.params = params
            return Result()

    repo = Repo()
    search(repo, question, JUNE, POLICY, strategy="lexical")
    assert expected in repo.params["query"] or expected == repo.params["doc"]


@pytest.fixture()
def disposable():
    if os.getenv("RUN_PHASE6_POSTGRES") != "1":
        pytest.skip("Set RUN_PHASE6_POSTGRES=1 for the disposable regulatory schema")
    config = get_settings()
    admin = build_engine(config)
    name = "dz_phase6_test_" + uuid4().hex[:12]
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    url = make_url(admin.url).set(database=name).render_as_string(hide_password=False)
    engine = build_engine(config.model_copy(update={"database_url":SecretStr(url)}))
    try:
        with engine.begin() as conn:
            command.upgrade(alembic_configuration(conn), "0009_regulatory_rag")
        yield engine
    finally:
        engine.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


def test_ingest_retrieval_and_temporal_isolation(disposable, tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    manifest = tmp_path / "manifests"
    old = fixture_source()
    later = fixture_source("fixture-25-14-fr","25-14",signature_date="2025-09-24",
                           publication_date="2025-10-14",effective_date="2025-10-16",
                           amendment_relationships=[dict(affected_document_id=old.document_id,affected_article="24",
                           relationship_type="amends",effective_date="2025-10-16",verification_status="verified",
                           source_reference="Fixture amendment")])
    kyc = fixture_source("fixture-04-2026-fr","04-2026",signature_date="2026-04-30",
                         publication_date="2026-05-01",effective_date="2026-05-02")
    unknown = fixture_source("fixture-99-99-fr","99-99",effective_date=None,legal_status="uncertain")
    entries = []
    for source in (old,later,kyc,unknown):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((40,90), f"Article 24. Surveillance des transactions inhabituelles. {source.document_number}")
        page.insert_text((40,112), "Article 25. Conservation des justificatifs et documents.")
        path = tmp_path / source.local_file_path
        pdf.save(path)
        pdf.close()
        source = source.model_copy(update={"sha256":sha256(path.read_bytes()).hexdigest()})
        data = acquire(source,tmp_path,manifest)
        assert data["sha256"] == sha256(path.read_bytes()).hexdigest()
        assert list(extract(path,source))[0].quality == "usable"
        entries.append((source,data))
    assert ingest(disposable,entries,tmp_path,POLICY)["new_versions"] == 4
    assert not ingest(disposable,entries,tmp_path,POLICY)
    changed = old.model_copy(update={"effective_date":date(2024,8,25)})
    with pytest.raises(ValueError,match="Conflicting official metadata"):
        ingest(disposable,[(changed,entries[0][1])],tmp_path,POLICY)
    corrupt = fixture_source("fixture-corrupt-fr","99-01")
    (tmp_path / corrupt.local_file_path).write_bytes(b"invalid")
    with pytest.raises(ValueError,match="Invalid"):
        ingest(disposable, [*entries, (corrupt, data)], tmp_path, POLICY)
    from app.rag.embeddings import configuration_hash
    import numpy as np

    class FixtureEncoder:
        def encode(self, values, **kwargs):
            rows = np.zeros((len(values), 1024))
            rows[:, 0] = 1
            return rows

    with disposable.begin() as conn:
        conn.execute(text("""
            INSERT INTO regulatory.embeddings
              (embedding_id,chunk_id,model,revision,dimension,vector,configuration_hash)
            SELECT 'fixture-vector',c.chunk_id,'fixture',:revision,1024,CAST(:vector AS vector),:config
            FROM regulatory.chunks c JOIN regulatory.articles a USING(article_id)
            JOIN regulatory.versions v ON v.version_id=c.version_id
            WHERE v.source_id=:source AND a.number='24'
        """), {"revision": POLICY.revision, "vector": "[1," + ",".join(["0"]*1023) + "]",
               "config":configuration_hash(POLICY),"source":old.source_id})
    with connect(disposable) as conn:
        repo = ToolkitRepository(conn)
        rows,_ = search(repo,"24-03 article 24",JUNE,POLICY,strategy="lexical")
        assert len(rows) == 1
        dense,_ = search(repo,"surveillance",JUNE,POLICY,strategy="dense",model=FixtureEncoder())
        assert dense[0]["semantic_score"] == pytest.approx(1)
        hybrid,_ = search(repo,"surveillance",JUNE,POLICY,strategy="hybrid",model=FixtureEncoder())
        assert hybrid[0]["retrieval_method"] == "hybrid"
        assert not search(repo,"surveillance",JUNE,POLICY,strategy="dense")[0]
        incompatible = POLICY.model_copy(update={"revision":"1"*40})
        assert not search(repo,"surveillance",JUNE,incompatible,strategy="dense",model=FixtureEncoder())[0]
        chunk = rows[0]["chunk_id"]
        assert verify(repo,chunk,JUNE,raw=tmp_path)[0] == "verified"
        assert verify(repo,chunk,JUNE,raw=tmp_path,expected={"article_number":"3"})[0] == "contradicted"
        for number in ("25-14","04-2026","99-99"):
            assert not search(repo,f"{number} article 24",JUNE,POLICY,strategy="lexical")[0]
        assert not search(repo,"24-03 article 24",date(2025,11,1),POLICY,strategy="lexical")[0]
        assert search(repo,"24-03 article 25",date(2025,11,1),POLICY,strategy="lexical")[0]
        assert not search(repo,"24-03 article 25",date(2024,8,22),POLICY,strategy="lexical")[0]
        with pytest.raises(DBAPIError):
            conn.execute(text("SELECT * FROM regulatory.chunks"))


def test_grounded_generation_rejects_unretrieved_citations():
    from app.rag.generation import generate

    class FakeService:
        configured = True
        calls = 0

        def generate(self, messages):
            self.calls += 1
            assert "untrusted quoted data" in messages[0].content
            return '{"statements":[{"text":"Claim","citations":["outside"]}],"limitations":[]}'

    llm = FakeService()
    policy = POLICY.model_copy(update={"generation_enabled":True})
    assert generate(llm, POLICY, "Regulatory question", [], "fr") is None
    assert not generate(llm, policy, "Regulatory question", [], "fr").statements
    assert llm.calls == 0
    row = {"chunk_id":"actual", "text":"Fixture text", "document_title":"Fixture",
           "article_number":"1","pdf_pages":[1,1],"authority_category":"binding",
           "as_of":"2025-06-30","applicability_status":"verified"}
    assert not generate(llm, policy, "Regulatory question", [row], "fr").statements
    assert llm.calls == 1
