from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Period(BaseModel):
    start: datetime
    end: datetime


class Reference(BaseModel):
    model_config = ConfigDict(frozen=True)
    kind: Literal["customer", "account", "kyc", "financial", "complaint", "document"]
    identifier: str


class Result(BaseModel):
    rule_id: str
    rule_version: str
    rule_name: str
    family: str
    entity_type: Literal["account", "customer"]
    entity_id: str
    account_id: str
    customer_id: str
    observation_period: Period
    baseline_period: Period
    triggered: bool
    observed_value: dict
    baseline_value: dict
    comparison_method: str
    technical_priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    trigger_reason: str
    supporting_transaction_ids: list[str]
    baseline_transaction_ids: list[str]
    supporting_record_references: list[Reference]
    data_availability: Literal["available", "insufficient_data", "missing_information", "not_applicable"]
    limitations: list[str]
    anchor_id: str | None = None
    strength: int = 0


class Alert(BaseModel):
    alert_id: str
    fingerprint: str
    account_id: str
    customer_id: str
    alert_type: str
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    priority_explanation: str
    trigger_reason: str
    observation_period: Period
    baseline_period: Period
    monitoring_timestamp: datetime
    anchor_id: str
    hits: list[Result]
