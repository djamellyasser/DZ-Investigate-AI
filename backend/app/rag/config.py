"""Validated regulatory corpus configuration."""
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[3]
OFFICIAL = frozenset({"bank-of-algeria.dz", "www.bank-of-algeria.dz", "joradp.dz",
                      "www.joradp.dz", "ctrf.mf.gov.dz", "fatf-gafi.org", "www.fatf-gafi.org", "menafatf.org", "www.menafatf.org"})


def official_url(value: str) -> str:
    url = urlsplit(value)
    if (url.scheme != "https" or url.hostname not in OFFICIAL or url.username
            or url.password or url.port not in (None, 443)):
        raise ValueError("Unapproved regulatory source")
    return value


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Amendment(Strict):
    affected_document_id: str
    affected_article: str | None = None
    relationship_type: Literal["amends", "repeals", "supplements"]
    effective_date: date | None = None
    verification_status: Literal["verified", "uncertain"]
    source_reference: str


class Source(Strict):
    source_id: str = Field(pattern=r"^[a-z0-9-]+$")
    document_id: str = Field(pattern=r"^[a-z0-9-]+$")
    document_title: str
    document_number: str
    issuing_authority: str
    document_type: Literal["national_legislation", "executive_decree", "banking_regulation",
                           "official_instruction", "official_guideline", "international_standard",
                           "international_evaluation_report"]
    jurisdiction: Literal["DZ", "international"] = "DZ"
    authority_category: Literal["binding", "guidance", "context"]
    language: Literal["fr", "ar", "en"]
    source_url: str
    publication_date: date | None = None
    signature_date: date | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    legal_status: Literal["verified", "uncertain", "context"]
    amendment_relationships: tuple[Amendment, ...] = ()
    verification_status: Literal["verified", "pending"]
    local_file_path: str
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    page_start: int = Field(default=1, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    metadata_basis: str

    @model_validator(mode="after")
    def validate_source(self):
        official_url(self.source_url)
        if self.local_file_path != f"{self.source_id}.pdf":
            raise ValueError("Use the source identifier as the PDF filename")
        if self.legal_status == "verified" and not (self.publication_date and self.effective_date and self.verification_status == "verified"):
            raise ValueError("Verified applicability requires verified dates")
        if self.expiration_date and self.effective_date and self.expiration_date <= self.effective_date:
            raise ValueError("Invalid applicability interval")
        if self.page_end and self.page_end < self.page_start:
            raise ValueError("Invalid page range")
        return self


class Settings(Strict):
    revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    device: str = "cpu"
    precision: Literal["float32", "bfloat16"] = "float32"
    batch_size: int = Field(default=4, ge=1, le=64)
    max_length: int = Field(default=1024, ge=64, le=8192)
    target_tokens: int = Field(default=450, ge=32, le=1024)
    overlap_tokens: int = Field(default=60, ge=0, le=200)
    semantic_candidates: int = Field(default=30, ge=1, le=100)
    lexical_candidates: int = Field(default=30, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1)
    enable_ocr: bool = False
    generation_enabled: bool = False

    @model_validator(mode="after")
    def validate_lengths(self):
        if not self.overlap_tokens < self.target_tokens <= self.max_length - 2:
            raise ValueError("Invalid tokenizer budget")
        return self


@lru_cache
def settings():
    return Settings.model_validate(yaml.safe_load((ROOT / "configs/regulatory_rag.yaml").read_text()))


def sources():
    entries = [Source.model_validate(row) for row in yaml.safe_load((ROOT / "configs/regulatory_sources.yaml").read_text())]
    if len({row.source_id for row in entries}) != len(entries):
        raise ValueError("Duplicate regulatory source identifier")
    return entries
