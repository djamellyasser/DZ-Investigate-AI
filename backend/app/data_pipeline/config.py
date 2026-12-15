from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs" / "dataset_config.yaml"
Positive = Annotated[int, Field(gt=0, le=100_000_000)]
ScenarioKind = Literal["normal", "legitimate_unusual", "potentially_suspicious",
                       "incomplete_information", "contradictory_information"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Segment(StrictModel):
    weight: Positive
    occupation: str
    employment_status: str
    income_source: str
    income_dzd: tuple[Positive, Positive]
    ages: tuple[Annotated[int, Field(ge=18, le=100)], Annotated[int, Field(ge=18, le=100)]]
    activity: Annotated[float, Field(gt=0, le=10)]
    business: bool = False

    @model_validator(mode="after")
    def ordered_ranges(self):
        if self.income_dzd[0] > self.income_dzd[1] or self.ages[0] > self.ages[1]:
            raise ValueError("Segment ranges must be ordered")
        return self


class DatasetConfig(StrictModel):
    dataset_name: Literal["DZ-BankSim"] = "DZ-BankSim"
    country: Literal["Algeria"] = "Algeria"
    currency: Literal["DZD"] = "DZD"
    random_seed: int = Field(default=42, ge=0)
    customers: Positive = 1000
    accounts: Positive = 1500
    banks: Positive = 10
    merchants: Positive = 200
    transactions: Positive = 100000
    history_months: int = Field(default=6, ge=1, le=120)
    history_start: date
    segments: dict[str, Segment] = Field(min_length=1)
    arabic_name_probability: float = Field(default=0.35, ge=0, le=1)
    opening_balance_income_months: tuple[float, float] = (0.5, 2.5)
    opening_balance_floor_dzd: Positive = 500
    monthly_variation: float = Field(default=0.12, ge=0, lt=1)
    seasonal_spending: dict[int, Annotated[float, Field(gt=0, le=5)]] = Field(default_factory=dict)
    route_weights: dict[str, Annotated[float, Field(gt=0, le=100)]]
    merchant_category_weights: dict[str, Positive]
    merchant_spend_factors: dict[str, Annotated[float, Field(gt=0, le=5)]]
    amount_anchors_dzd: dict[str, Positive]
    failed_probability: float = Field(default=0.012, ge=0, le=1)
    rejected_probability: float = Field(default=0.008, ge=0, le=1)
    scenarios: dict[ScenarioKind, Annotated[int, Field(ge=0, le=10000)]]

    @model_validator(mode="after")
    def feasible(self):
        if self.accounts < self.customers or self.merchants > self.accounts:
            raise ValueError("Require accounts >= customers and merchants <= accounts")
        if sum(self.scenarios.values()) > self.transactions:
            raise ValueError("Require at least one transaction per evaluation case")
        if self.failed_probability + self.rejected_probability > 1:
            raise ValueError("Failure and rejection probabilities must sum to at most one")
        low, high = self.opening_balance_income_months
        if not 0 <= low <= high <= 20:
            raise ValueError("Opening balance multipliers must be ordered within 0–20")
        if any(not 1 <= month <= 12 for month in self.seasonal_spending):
            raise ValueError("Seasonal month keys must be between 1 and 12")
        from app.data_pipeline.domain import CATEGORIES, OPTIONAL_ROUTES

        if set(self.route_weights) != set(OPTIONAL_ROUTES) or set(self.amount_anchors_dzd) != set(OPTIONAL_ROUTES):
            raise ValueError("Provide weights and amount anchors for each optional route")
        if set(self.merchant_category_weights) != set(CATEGORIES) or set(self.merchant_spend_factors) != set(CATEGORIES):
            raise ValueError("Provide weights and spend factors for each merchant category")
        return self


def load_config(path: Path = DEFAULT_CONFIG) -> DatasetConfig:
    return DatasetConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
