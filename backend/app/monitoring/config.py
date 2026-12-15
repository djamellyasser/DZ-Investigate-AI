from datetime import date, datetime, time
from hashlib import sha256
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.config import ROOT

RULE_IDS = tuple(f"R{i:02d}" for i in range(1, 11))
ZONE = ZoneInfo("Africa/Algiers")
DEFAULT = ROOT / "configs" / "alert_rules.yaml"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Engine(Strict):
    version: str = "1.0.0"
    timezone: Literal["Africa/Algiers"] = "Africa/Algiers"
    random_seed: int = 42  # Recorded for reproducibility; the engine makes no random selections.


class Period(Strict):
    observation_start: date
    observation_end_exclusive: date
    observation_days: int = Field(default=5, ge=1, le=31)
    baseline_days: int = Field(default=151, ge=7, le=366)
    min_baseline_days: int = Field(default=28, ge=1)

    @model_validator(mode="after")
    def validate_dates(self):
        days = (self.observation_end_exclusive - self.observation_start).days
        if not 1 <= days <= 366 or self.min_baseline_days > self.baseline_days:
            raise ValueError("Invalid monitoring period or minimum history")
        return self


class Rule(Strict):
    enabled: bool = True
    version: str = "1.0.0"
    min_samples: int = Field(default=10, ge=0)
    min_observed: int = Field(default=1, ge=1)
    min_amount_centimes: int = Field(default=0, ge=0)
    ratio_bps: int = Field(default=20000, ge=1)
    share_bps: int = Field(default=2000, ge=0, le=10000)
    mad_multiplier: int = Field(default=6, ge=1)
    percentile: int = Field(default=95, ge=50, le=100)
    method: Literal["mad", "percentile"] = "mad"
    rapid_hours: int = Field(default=36, ge=1, le=168)
    min_distinct_months: int = Field(default=2, ge=1, le=12)
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    critical_count: int = Field(default=0, ge=0)
    critical_share_bps: int = Field(default=8000, ge=0, le=10000)
    complaint_types: tuple[str, ...] = ("Disputed transaction", "Unrecognized transaction", "Incorrect merchant charge", "Duplicate payment complaint")


class Output(Strict):
    target_alert_count: int = Field(default=100, ge=0, le=10000)
    deduplication_enabled: bool = True
    rule_coverage_first: bool = True


class Config(Strict):
    engine: Engine
    monitoring: Period
    output: Output
    rules: dict[str, Rule]

    @model_validator(mode="after")
    def validate_rules(self):
        if set(self.rules) != set(RULE_IDS):
            raise ValueError("Exactly rules R01 through R10 must be configured")
        return self

    @property
    def digest(self):
        import json
        return sha256(json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def local(day: date) -> datetime:
    return datetime.combine(day, time.min, ZONE)


def load_config(path=DEFAULT):
    return Config.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
