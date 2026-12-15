from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("pyarrow", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("reportlab", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("pypdf", reason="Install backend/requirements-enrichment.txt")

from pypdf import PdfReader
import pyarrow.parquet as pq

from app.data_pipeline.config import ROOT, load_config as phase1_config
from app.data_pipeline.enrichment import pipeline
from app.data_pipeline.enrichment.complaint_generator import status_at as complaint_at, view_at as complaint_view
from app.data_pipeline.enrichment.config import load_config
from app.data_pipeline.enrichment.document_generator import render_samples, status_at as document_at, view_at as document_view
from app.data_pipeline.enrichment.financial_profiles import centime_mean, centime_median, generate as financial
from app.data_pipeline.enrichment.kyc_generator import profile_at, verification_at, view_at as kyc_view
from app.data_pipeline.enrichment.provenance import Inputs, WATERMARK, protected_hashes
from app.data_pipeline.enrichment.schemas import TABLES, as_table
from app.data_pipeline.enrichment.validation import SENSITIVE, validate
from app.data_pipeline.exporter import read_tables, write_parquet
from app.data_pipeline.pipeline import generate as phase1_generate
from app.data_pipeline.validation import validate as validate_phase1


@pytest.fixture(scope="module")
def fixture():
    phase1 = phase1_config().model_copy(update={
        "customers": 18, "accounts": 25, "banks": 4, "merchants": 12, "transactions": 500,
        "history_months": 2, "scenarios": {"normal": 2, "legitimate_unusual": 2, "contradictory_information": 1},
    })
    config = load_config()
    config = config.model_copy(update={
        "as_of_date": date(2025, 2, 28),
        "documents": config.documents.model_copy(update={"target_records": 72, "pdf_sample_count": 8}),
        "complaints": config.complaints.model_copy(update={"target_records": 16}),
    })
    tables, original = phase1_generate(phase1)
    return config, phase1, tables, original


def test_pipeline_reproducible_and_preserves_inputs(fixture, tmp_path):
    config, phase1, tables, original = fixture
    source = tmp_path / "original"
    for name, table in tables.items():
        write_parquet(table, source / f"{name}.parquet")
    original_path = tmp_path / "case-fixture.parquet"
    from app.data_pipeline.exporter import EVALUATION_SCHEMA
    import pyarrow as pa

    write_parquet(pa.Table.from_pylist(original, schema=EVALUATION_SCHEMA), original_path)
    before = protected_hashes(source, original_path)
    inputs = Inputs.from_tables(read_tables(source))
    a, rng = pipeline.generate(inputs, config, phase1)
    render_samples(a["documents"], config, rng, tmp_path / "a")
    b, rng = pipeline.generate(inputs, config, phase1)
    render_samples(b["documents"], config, rng, tmp_path / "b")
    assert a == b
    cases = pipeline.cases(original, inputs, a, config)
    assert cases == pipeline.cases(original, inputs, b, config)
    result = validate(inputs, config, phase1, a, original, cases, tmp_path / "a")
    assert result["valid"], result["errors"]
    assert result["pdf_count"] == 8
    assert protected_hashes(source, original_path) == before
    assert validate_phase1(tables, phase1)["reconciliation"]["difference_minor"] == 0
    assert Counter(row["customer_id"] for row in a["kyc_profiles"] if row["is_current"]) == dict.fromkeys(inputs.customers, 1)
    assert len({row["document_id"] for row in a["documents"]}) == config.documents.target_records
    assert set(row["case_id"] for row in cases) == {c["case_id"] for c in original}
    for name, contract in TABLES.items():
        assert not {"case_id", "expected_observations", "context_tags"} & set(contract.names)
        assert b"DZ-EVAL-" not in str(as_table(a[name], contract).to_pylist()).encode()
    assert any(row["supplemental_evidence"] for row in cases)
    for d in a["documents"]:
        if d["file_path"]:
            first = tmp_path / "a" / d["file_path"]
            assert first.read_bytes() == (tmp_path / "b" / d["file_path"]).read_bytes()
            assert WATERMARK in PdfReader(first).pages[0].extract_text()
            assert not SENSITIVE.search(d["extracted_text"])


def test_exact_financial_amounts_and_snapshot_cutoff():
    jan, feb = date(2025, 1, 1), date(2025, 2, 1)

    def tx(tid, day, sender, receiver, amount, status="completed", purpose="Bank transfer"):
        return dict(transaction_id=tid, timestamp=datetime.combine(
            day, datetime.min.time(), ZoneInfo("Africa/Algiers")),
            sender_account_id=sender, receiver_account_id=receiver, amount_dzd=amount,
            transaction_status=status, transaction_type=purpose, payment_channel="Bank transfer", merchant_id=None)

    accounts = [{"account_id": aid, "opening_date": jan} for aid in ("a", "b")]
    transactions = [tx("salary", jan, None, "a", 101, purpose="Salary payment"),
                    tx("own", jan, "a", "b", 80),
                    tx("out", jan, "b", "external", 20),
                    tx("failed", jan, "a", "external", 900, "failed"),
                    tx("feb", feb, None, "b", 111, purpose="Salary payment")]
    inputs = Inputs({}, {}, {}, {}, {}, {"c": accounts}, {"c": transactions})
    config = load_config().model_copy(update={"as_of_date": date(2025, 2, 28)})
    rows = financial(inputs, config, [], jan)
    first, second = rows
    assert first["monthly_transaction_count"] == 4
    assert first["observed_average_monthly_inflow_centimes"] == 101
    assert first["observed_average_monthly_outflow_centimes"] == 20
    assert first["observed_average_transaction_amount_centimes"] == 61
    assert first["median_transaction_amount_centimes"] == 61
    assert centime_mean([101, 20]) == centime_median([101, 20]) == 61
    assert first["own_account_transfer_ids"] == ["own"] and first["failed_transaction_count"] == 1
    assert first["available_from"] == feb and "feb" not in first["source_transaction_ids"]
    assert not first["recurring_income_sources"] and second["recurring_income_sources"] == ["Salary payment"]
    assert second["observed_average_monthly_inflow_centimes"] == 111


def test_point_in_time_views():
    initial = date(2025, 1, 1)
    submitted, verified, expires = (initial + timedelta(days=i) for i in (3, 6, 9))
    document = dict(requested_date=initial, submission_date=submitted, verification_date=verified,
                    expiration_date=expires, verification_requested_date=submitted, verification_status="verified", extracted_text="future contents")
    assert document_at(document, initial - timedelta(days=1)) is None
    assert document_at(document, initial) == "missing"
    assert document_at(document, submitted) == "pending_verification"
    assert document_at(document, verified) == "verified"
    assert document_at(document, expires + timedelta(days=1)) == "expired"
    assert document_view(document, initial)["extracted_text"] is None
    assert document_view(document, submitted)["verification_date"] is None
    assert document_view(document, verified)["verification_status"] == "verified"
    complaint = {"submission_date": submitted, "resolution_date": verified}
    assert complaint_at(complaint, initial) is None
    assert complaint_at(complaint, submitted) == "open"
    assert complaint_at(complaint, verified) == "resolved"
    assert complaint_view(complaint | {"resolution_summary": "future result"}, submitted)["resolution_summary"] is None
    first = dict(recorded_date=initial, valid_from=initial, valid_until=submitted,
                 last_review_date=initial, next_review_date=expires, verification_status="verified")
    second = first | dict(recorded_date=submitted, valid_from=submitted, valid_until=None,
                          last_review_date=verified)
    assert profile_at([first, second], initial) == first
    assert profile_at([first, second], submitted) == second
    assert verification_at(second, initial) is None
    assert verification_at(second, submitted) == "pending"
    assert verification_at(second, verified) == "verified"
    assert kyc_view([first, second], submitted)["last_review_date"] is None


def test_validator_flags_foreign_key_and_temporal_corruption(fixture, tmp_path):
    config, phase1, tables, original = fixture
    inputs = Inputs.from_tables(tables)
    data, rng = pipeline.generate(inputs, config, phase1)
    render_samples(data["documents"], config, rng, tmp_path)
    cases = pipeline.cases(original, inputs, data, config)
    submitted = next(row for row in data["documents"] if row["submission_date"])
    submitted["account_id"] = "DZ-ACC-UNKNOWN"
    submitted["submission_date"] = config.as_of_date + timedelta(days=1)
    result = validate(inputs, config, phase1, data, original, cases, tmp_path)
    assert not result["valid"]
    assert {"document_ownership", "document_dates"} <= result["errors"].keys()


def test_published_case_ids_match_original_when_artifacts_exist():
    original_path = ROOT / "evaluation/ground_truth/investigation_cases.parquet"
    enriched_path = ROOT / "evaluation/enriched_cases/enriched_cases.parquet"
    if not original_path.exists() or not enriched_path.exists():
        pytest.skip("Generate the two local releases to compare their case IDs")
    assert pq.read_table(original_path)["case_id"].to_pylist() == pq.read_table(enriched_path)["case_id"].to_pylist()
