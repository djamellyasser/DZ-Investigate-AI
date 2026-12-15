from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, model_validator

Record = dict[str, JsonValue]
ID = Annotated[str, Field(min_length=1, max_length=100)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Schema):
    source_type: Literal["alert", "monitoring_rule_hit", "transaction", "customer", "account", "institution",
                         "financial_profile", "kyc_profile", "document", "complaint", "merchant", "regulatory_article"]
    record_id: ID
    field: Annotated[str, Field(max_length=100)] | None = None
    source_system: Literal["DZ-BankSim", "DZ-Regulatory"] = "DZ-BankSim"
    availability_cutoff: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_source_system(self):
        if (self.source_type == "regulatory_article") != (self.source_system == "DZ-Regulatory"):
            raise ValueError("Source type and source system differ")
        return self


class Metadata(Schema):
    as_of: AwareDatetime | None
    execution_time_ms: float
    record_count: int = 0
    has_more: bool = False
    query_count: int = 0


class Failure(Schema):
    code: str
    message: str


class ToolResult(Schema):
    tool_name: str
    status: Literal["success", "partial", "no_data", "not_found", "invalid_input", "insufficient_data",
                    "permission_denied", "unavailable", "error"]
    data: Record | None = None
    source_references: list[Source] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    metadata: Metadata
    error: Failure | None = None


class AlertIn(Schema):
    alert_id: ID


class CustomerIn(Schema):
    customer_id: ID


class AccountIn(Schema):
    account_id: ID


class Page(Schema):
    limit: int | None = Field(default=None, ge=1, le=200)
    cursor: str | None = Field(default=None, max_length=4096)


class Scope(Schema):
    account_id: ID | None = None
    customer_id: ID | None = None

    @model_validator(mode="after")
    def scope(self):
        if (self.account_id is None) == (self.customer_id is None):
            raise ValueError("Specify exactly one account or customer")
        return self


class Window(Schema):
    start_date: AwareDatetime | date
    end_date: AwareDatetime | date


class ActivityIn(Scope, Window, Page):
    direction: Literal["incoming", "outgoing", "both"] = "both"
    transaction_status: Literal["completed", "failed", "rejected"] | None = None
    payment_channel: ID | None = None
    transaction_type: ID | None = None
    counterparty_account_id: ID | None = None
    minimum_amount_centimes: int | None = Field(default=None, ge=0, le=9223372036854775807)
    maximum_amount_centimes: int | None = Field(default=None, ge=0, le=9223372036854775807)

    @model_validator(mode="after")
    def amounts(self):
        if self.maximum_amount_centimes is not None and (self.minimum_amount_centimes or 0) > self.maximum_amount_centimes:
            raise ValueError("Maximum amount is below minimum")
        return self


class StatsIn(Scope, Window):
    grouping: Literal["daily", "monthly", "both", "none"] = "both"


class ComparisonIn(Scope):
    observation_start: AwareDatetime | date
    observation_end: AwareDatetime | date
    baseline_start: AwareDatetime | date
    baseline_end: AwareDatetime | date
    comparison_metrics: tuple[Literal["attempts", "external_inflow_centimes", "external_outflow_centimes", "completed"], ...] = (
        "attempts", "external_inflow_centimes", "external_outflow_centimes", "completed",
    )


class FinancialIn(CustomerIn, Page):
    financial_profile_id: ID | None = None


class RelatedIn(AccountIn, Window, Page):
    direction: Literal["incoming", "outgoing", "both"] = "both"
    max_hops: int | None = Field(default=None, ge=1, le=2)


class GraphIn(Window):
    root_account_id: ID
    max_hops: int | None = Field(default=None, ge=1, le=2)
    max_nodes: int | None = Field(default=None, ge=1, le=100)
    max_edges: int | None = Field(default=None, ge=1, le=300)


class KYCIn(CustomerIn, Page):
    account_id: ID | None = None
    document_type: ID | None = None
    document_status: Literal["available", "missing", "expired", "pending_verification", "verified", "inconsistent"] | None = None


class ComplaintsIn(CustomerIn, Window, Page):
    account_id: ID | None = None
    transaction_id: ID | None = None


class RegulationIn(Schema):
    query: str = Field(min_length=1, max_length=2000)
    language: Literal["fr", "ar", "en"] | None = None
    document_type: ID | None = None
    article_reference: ID | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class ClaimIn(Schema):
    claim_type: Literal["transaction_exists", "transaction_amount", "transaction_timestamp", "transaction_status",
                        "account_owner", "customer_field", "kyc_verification_status", "document_exists", "document_hash", "complaint_reference",
                        "rule_observation", "transaction_count", "financial_aggregate", "financial_profile_value", "regulatory_citation"]
    source_references: list[Source] = Field(default_factory=list, max_length=200)
    claimed_value: JsonValue = None
    calculation_parameters: StatsIn | None = None
    field: ID | None = None


class DraftIn(Schema):
    alert_id: ID | None = None
    investigation_id: ID | None = None
    draft_observations: list[Annotated[str, Field(min_length=1, max_length=1500)]] = Field(min_length=1, max_length=20)
    verified_source_references: list[Source] = Field(min_length=1, max_length=100)
    limitations: list[Annotated[str, Field(max_length=600)]] = Field(default_factory=list, max_length=20)
    missing_information: list[Annotated[str, Field(max_length=600)]] = Field(default_factory=list, max_length=20)
    draft_status: Literal["DRAFT", "READY_FOR_REVIEW"] = "DRAFT"
    expected_revision: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def target(self):
        if (self.alert_id is None) == (self.investigation_id is None):
            raise ValueError("Specify exactly one draft target")
        return self


class AlertOut(Schema):
    alert: Record
    rule_hits: list[Record]
    supporting_transactions: list[Record]
    transaction_reference_count: int
    related_records: list[Source]


class CustomerOut(Schema):
    customer: Record
    declarations: Record | None
    simulated_verification: Record | None
    accounts: list[Record]
    financial_profile_ids: list[str]
    missing_information: list[str]


class AccountOut(Schema):
    account: Record
    institution: Record
    profile: Record | None
    merchants: list[Record]
    supported_payment_channels: list[str]


class TransactionsOut(Schema):
    transactions: list[Record]
    next_cursor: str | None


class SourceSet(Schema):
    formula: str
    scope: list[str]
    start: AwareDatetime
    end_exclusive: AwareDatetime
    filters: Record
    record_count: int
    sha256: str
    sample_transaction_ids: list[str]
    resolution: str


class StatsOut(Schema):
    figures: Record
    provenance: SourceSet


class ComparisonOut(Schema):
    observation: StatsOut
    baseline: StatsOut
    differences: dict[str, Record]
    counterparty_changes: Record
    channel_changes: Record
    sufficient: bool


class FinancialOut(Schema):
    profiles: list[Record]
    source_transactions: list[Record]
    next_cursor: str | None


class RelatedOut(Schema):
    next_cursor: str | None
    relationships: list[Record]
    truncated: bool


class GraphOut(Schema):
    analytics: Record = Field(default_factory=dict)
    cytoscape: Record = Field(default_factory=dict)
    nodes: list[Record]
    edges: list[Record]
    metadata: Record


class KYCOut(Schema):
    kyc: Record | None
    documents: list[Record]
    missing_documents: list[Record]
    next_cursor: str | None


class ComplaintsOut(Schema):
    complaints: list[Record]
    next_cursor: str | None


class Passage(Schema):
    passage: str
    document_title: str
    article_number: str | None
    publication_date: date | None
    source_url: str
    page_reference: str | None
    retrieval_metadata: Record


class RegulationOut(Schema):
    passages: list[Passage]


class ClaimOut(Schema):
    verification_status: Literal["verified", "contradicted", "partially_verified", "not_verifiable",
                                 "missing_source", "unavailable_at_cutoff"]
    claimed_value: JsonValue
    retrieved_value: JsonValue = None
    verified_source_references: list[Source]
    contradictions: list[str]
    missing_references: list[Source]
    historical_availability: Record
    method: str
    limitations: list[str]


class DraftOut(Schema):
    draft_id: str
    revision: int
    draft_status: str
    idempotent: bool
