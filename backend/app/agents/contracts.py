"""Structured outputs keep unverified narrative out of factual report sections."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from app.tools.schemas import Record, Source

Branch = Literal["customer", "transaction", "compliance"]
Gap = Literal["identity_documentation", "transaction_purpose", "counterparty_context",
              "source_of_funds", "regulatory_applicability", "complaint_followup"]
Hypothesis = Literal["ordinary_customer_activity", "legitimate_exceptional_income",
                     "payment_processing_issue", "commercial_activity", "incomplete_records"]


class Structured(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Plan(Structured):
    branches: list[Branch] = Field(min_length=1, max_length=3)
    missing: list[Gap] = Field(default_factory=list, max_length=6)


class Selection(Structured):
    facts: list[str] = Field(default_factory=list, max_length=8)
    missing: list[Gap] = Field(default_factory=list, max_length=6)


class HypothesisCheck(Structured):
    hypothesis: Hypothesis
    rationale: str = Field(max_length=350)
    support: list[str] = Field(default_factory=list, max_length=5)
    contradiction: list[str] = Field(default_factory=list, max_length=5)
    missing: str = Field(min_length=1, max_length=250)


class Assessment(Selection):
    checks: list[HypothesisCheck] = Field(default_factory=list, max_length=3)
    alternatives: list[Hypothesis] = Field(default_factory=list, max_length=5)
    research: list[Branch] = Field(default_factory=list, max_length=3)


class Fact(Structured):
    id: str
    description: str
    value: JsonValue
    verification_arguments: Record
    references: list[Source] = Field(default_factory=list)
    provenance: Record | None = None


class Finding(Structured):
    context: Record = Field(default_factory=dict)
    facts: list[Fact] = Field(default_factory=list)
    missing: list[Gap] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class Draft(Structured):
    status: Literal["draft"] = "draft"
    alert_id: str
    facts: list[Fact]
    analysis: Record = Field(default_factory=dict)
    alternatives_to_test: list[Hypothesis]
    uncertainties: list[str]
    missing_information: list[Gap]
