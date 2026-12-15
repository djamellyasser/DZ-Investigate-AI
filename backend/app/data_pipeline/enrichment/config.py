from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from app.data_pipeline.config import ROOT, StrictModel

DEFAULT_CONFIG = ROOT / "configs" / "enrichment_config.yaml"
KYC_STATES = ("verified", "pending", "incomplete", "expired", "requires_update")
DOC_STATES = ("available", "missing", "expired", "pending_verification", "verified", "inconsistent")


class KYCConfig(StrictModel):
    generate_historical_versions: bool = True
    historical_fraction: float = Field(default=0.35, ge=0, le=1)
    status_weights: dict[str, float]


class DocumentsConfig(StrictModel):
    target_records: int = Field(default=4000, ge=1)
    generate_pdf_samples: bool = True
    pdf_sample_count: int = Field(default=75, ge=0)
    status_weights: dict[str, float]


class ComplaintConfig(StrictModel):
    target_records: int = Field(default=250, ge=0)


class FinancialConfig(StrictModel):
    generate_monthly_snapshots: bool = True


class EvaluationConfig(StrictModel):
    preserve_existing_cases: Literal[True] = True
    enrich_existing_cases: bool = True


class PrivacyConfig(StrictModel):
    fictional_identities_only: Literal[True] = True
    watermark_all_documents: Literal[True] = True
    isolate_evaluation_labels: Literal[True] = True


class Config(StrictModel):
    random_seed: int = Field(default=42, ge=0)
    as_of_date: date = date(2025, 6, 30)
    kyc: KYCConfig
    documents: DocumentsConfig
    complaints: ComplaintConfig = Field(default_factory=ComplaintConfig)
    financial_profiles: FinancialConfig = Field(default_factory=FinancialConfig)
    evaluation: EvaluationConfig = Field(default_factory=EvaluationConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)

    @model_validator(mode="after")
    def valid_weights(self):
        for weights, states in ((self.kyc.status_weights, KYC_STATES),
                                (self.documents.status_weights, DOC_STATES)):
            if set(weights) != set(states) or min(weights.values()) < 0 or sum(weights.values()) <= 0:
                raise ValueError("Provide nonnegative weights for every supported state")
        return self


def load_config(path: Path = DEFAULT_CONFIG):
    return Config.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
