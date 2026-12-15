"""SQLAlchemy metadata for the isolated regulatory corpus."""
from sqlalchemy import (CheckConstraint, Column, Computed, Date, DateTime, ForeignKey,
                        Index, Integer, String, Table, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.types import UserDefinedType

from app.db.base import Base


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kwargs):
        return "vector(1024)"


def table(name, *columns):
    return Table(name, Base.metadata, *columns, schema="regulatory")


def key(name):
    return Column(name, String(100), primary_key=True)


def fk(name, table_name, target, *, nullable=False):
    return Column(name, String(100), ForeignKey(f"regulatory.{table_name}.{target}", ondelete="RESTRICT"), nullable=nullable)


documents = table("documents", key("document_id"), Column("number", Text, nullable=False),
                  Column("title", Text, nullable=False), Column("authority", Text, nullable=False),
                  Column("document_type", Text, nullable=False), Column("jurisdiction", Text, nullable=False),
                  Column("category", Text, nullable=False))
versions = table("versions", key("version_id"), fk("document_id", "documents", "document_id"),
                 Column("source_id", Text, nullable=False), Column("language", String(2), nullable=False),
                 Column("signature_date", Date), Column("publication_date", Date),
                 Column("effective_from", Date), Column("effective_until", Date),
                 Column("legal_status", Text, nullable=False), Column("verification_status", Text, nullable=False),
                 Column("source_url", Text, nullable=False), Column("final_url", Text, nullable=False),
                 Column("file_path", Text, nullable=False), Column("sha256", String(64), nullable=False),
                 Column("acquired_at", DateTime(timezone=True), nullable=False),
                 Column("processing_hash", String(64), nullable=False), Column("metadata_basis", Text, nullable=False),
                 CheckConstraint("effective_until IS NULL OR effective_from IS NULL OR effective_until > effective_from"),
                 CheckConstraint("language IN ('ar','fr','en')"),
                 UniqueConstraint("source_id", "sha256", "processing_hash"))
pages = table("pages", key("page_id"), fk("version_id", "versions", "version_id"),
              Column("pdf_page", Integer, nullable=False), Column("printed_page", Integer),
              Column("original_text", Text, nullable=False), Column("normalized_text", Text, nullable=False),
              Column("method", Text, nullable=False), Column("quality", Text, nullable=False),
              Column("coordinates", JSONB, nullable=False), UniqueConstraint("version_id", "pdf_page"),
              CheckConstraint("pdf_page > 0"))
articles = table("articles", key("article_id"), fk("version_id", "versions", "version_id"),
                 Column("number", Text, nullable=False), Column("structure", JSONB, nullable=False),
                 Column("original_text", Text, nullable=False), Column("start_page", Integer, nullable=False),
                 Column("end_page", Integer, nullable=False), Column("effective_from", Date),
                 Column("effective_until", Date), CheckConstraint("end_page >= start_page"))
chunks = table("chunks", key("chunk_id"), fk("version_id", "versions", "version_id"),
               fk("article_id", "articles", "article_id", nullable=True),
               Column("chunk_index", Integer, nullable=False), Column("original_text", Text, nullable=False),
               Column("normalized_text", Text, nullable=False), Column("token_count", Integer, nullable=False),
               Column("start_page", Integer, nullable=False), Column("end_page", Integer, nullable=False),
               Column("content_hash", String(64), nullable=False), Column("page_fragments", JSONB, nullable=False),
               Column("lexical", TSVECTOR, Computed("to_tsvector('simple'::regconfig, normalized_text)", persisted=True)),
               UniqueConstraint("version_id", "chunk_index"), CheckConstraint("end_page >= start_page AND token_count > 0"))
Index("ix_regulatory_chunks_lexical", chunks.c.lexical, postgresql_using="gin")
embeddings = table("embeddings", key("embedding_id"), fk("chunk_id", "chunks", "chunk_id"),
                   Column("model", Text, nullable=False), Column("revision", String(40), nullable=False),
                   Column("dimension", Integer, nullable=False), Column("vector", Vector(), nullable=False),
                   Column("configuration_hash", String(64), nullable=False),
                   UniqueConstraint("chunk_id", "configuration_hash"), CheckConstraint("dimension = 1024"))
amendments = table("amendments", key("amendment_id"), fk("version_id", "versions", "version_id"),
                   fk("affected_document_id", "documents", "document_id"),
                   Column("affected_article", Text), Column("relationship_type", Text, nullable=False),
                   Column("effective_date", Date), Column("verification_status", Text, nullable=False),
                   Column("source_reference", Text, nullable=False))
runs = table("ingestion_runs", key("run_id"), Column("configuration_hash", String(64), nullable=False),
             Column("started_at", DateTime(timezone=True), nullable=False),
             Column("completed_at", DateTime(timezone=True), nullable=False),
             Column("status", Text, nullable=False), Column("metrics", JSONB, nullable=False))

TABLES = (documents, versions, pages, articles, chunks, embeddings, amendments, runs)
