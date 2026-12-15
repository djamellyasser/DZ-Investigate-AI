"""Deterministic internal tool contracts. No provider or public API registration."""
from app.tools import schemas as s
from app.tools.account_tools import get_account_details
from app.tools.alert_tools import get_alert
from app.tools.base import Tool
from app.tools.comparison_tools import compare_activity
from app.tools.complaint_tools import get_customer_complaints
from app.tools.customer_tools import get_customer_profile
from app.tools.document_tools import get_kyc_documents
from app.tools.evidence_tools import verify_evidence
from app.tools.financial_tools import get_financial_profile
from app.tools.investigation_tools import save_investigation
from app.tools.registry import Registry
from app.tools.regulatory_tools import search_regulations
from app.tools.relationship_tools import build_transaction_graph, get_related_accounts
from app.tools.statistics_tools import calculate_statistics
from app.tools.transaction_tools import get_transactions

TOOLS = (
    Tool("get_alert", "Retrieve the authorized monitoring alert and its evidence.", s.AlertIn, s.AlertOut, get_alert),
    Tool("get_customer_profile", "Retrieve scoped customer declarations and historical KYC.", s.CustomerIn, s.CustomerOut, get_customer_profile),
    Tool("get_account_details", "Retrieve account metadata and a completed-movement historical balance.", s.AccountIn, s.AccountOut, get_account_details),
    Tool("get_transactions", "Retrieve a filtered and cursor-paginated transaction history.", s.ActivityIn, s.TransactionsOut, get_transactions),
    Tool("calculate_statistics", "Calculate exact ledger statistics with a reproducible source set.", s.StatsIn, s.StatsOut, calculate_statistics),
    Tool("compare_activity", "Compare non-overlapping historical and observation windows.", s.ComparisonIn, s.ComparisonOut, compare_activity),
    Tool("get_financial_profile", "Retrieve available snapshots and paginated source associations.", s.FinancialIn, s.FinancialOut, get_financial_profile),
    Tool("get_related_accounts", "Retrieve bounded completed relationship data.", s.RelatedIn, s.RelatedOut, get_related_accounts),
    Tool("build_transaction_graph", "Build directed graph data without expanding unauthorized boundaries.", s.GraphIn, s.GraphOut, build_transaction_graph),
    Tool("get_kyc_documents", "Retrieve available KYC and document metadata with historical masks.", s.KYCIn, s.KYCOut, get_kyc_documents),
    Tool("get_customer_complaints", "Retrieve scoped complaints with historical resolution masking.", s.ComplaintsIn, s.ComplaintsOut, get_customer_complaints),
    Tool("search_regulations", "Retrieve official regulatory passages eligible at the trusted historical cutoff.", s.RegulationIn, s.RegulationOut, search_regulations),
    Tool("verify_evidence", "Independently check supported structured factual claims.", s.ClaimIn, s.ClaimOut, verify_evidence),
    Tool("save_investigation", "Save an authorized draft with source validation and revision checks.", s.DraftIn, s.DraftOut, save_investigation, permission="draft"),
)


def build_registry(reader, writer, policy, *, regulatory_model=None):
    registry = Registry(reader, writer, policy)
    registry.regulatory_model = regulatory_model
    for tool in TOOLS:
        registry.register(tool)
    return registry
