"""Portal integration against a disposable copy of the operational synthetic release."""
import os
import json
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from pydantic import SecretStr

from app.agents.demo import MockGroq
from app.core.config import get_settings
from app.db.session import build_engine
from app.main import create_app


@pytest.fixture(scope="module")
def portal_settings():
    if os.getenv("DZ_RUN_PORTAL_TESTS") != "1":
        pytest.skip("Set DZ_RUN_PORTAL_TESTS=1 with a migrated synthetic database")
    settings = get_settings()
    admin = build_engine(settings)
    name = "dz_portal_test_" + uuid4().hex[:12]
    source = admin.dialect.identifier_preparer.quote_identifier(admin.url.database)
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE {source}')
    isolated = settings.model_copy(update={
        "database_url": SecretStr(admin.url.set(database=name).render_as_string(hide_password=False)),
        "toolkit_reader_database_url": None, "toolkit_draft_database_url": None,
    })
    try:
        yield isolated
    finally:
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
        admin.dispose()


def test_portal_journey(portal_settings, monkeypatch):
    monkeypatch.setenv("DZ_DEMO_ANALYST_PASSWORD", "signed-test-analyst")
    monkeypatch.setenv("DZ_DEMO_ADMIN_PASSWORD", "signed-test-administrator")
    monkeypatch.delenv("INVESTIGATION_CHECKPOINT_DSN", raising=False)
    app = create_app(portal_settings)

    class Provider(MockGroq):
        configured = True

        def stream_text(self, messages, tokens, timeout):
            prompt = json.loads(messages[-1].content)
            source = prompt["sources"][0]
            excerpt = source["text"][:100].strip()
            invalid = {"text": "Invented citation", "citations": ["not-in-retrieval"], "quote": excerpt}
            valid = {"text": "The verified passage supports this excerpt.", "citations": [source["chunk_id"]],
                     "quote": excerpt}
            output = "\n".join(json.dumps(item, indent=2) for item in [invalid, valid]) + "\n"
            for offset in range(0, len(output), 23):
                yield output[offset:offset + 23]

    with TestClient(app, raise_server_exceptions=True) as client:
        app.state.llm = Provider()
        base = "/api/portal"
        assert client.get(base+"/dashboard").status_code == 401
        assert client.post(base+"/login", json={"username":"analyst","password":"invalid"}).status_code == 401
        assert client.post(base+"/login", json={"username":"analyst","password":"signed-test-analyst"},
                           headers={"Origin":"https://untrusted.example"}).status_code == 403
        login = client.post(base+"/login", json={"username":"analyst","password":"signed-test-analyst"})
        assert login.status_code == 200 and "HttpOnly" in login.headers["set-cookie"]
        analyst = client.cookies.get("dz_session")
        assert client.get(base+"/transactions/export").status_code == 403
        data = client.get(base+"/dashboard").json()
        assert sum(item["value"] for item in data["priorities"]) == 100
        assert data["volume"]["attempts"] == 100_000
        assert client.post(base+"/regulatory-chats", json={"mode":"historical","as_of":"2999-01-01"}).status_code == 422
        chat = client.post(base+"/regulatory-chats", json={"mode":"historical","as_of":"2025-07-01","language":"fr"}).json()["id"]
        sent = client.post(base+f"/regulatory-chats/{chat}/answer", json={"question":"vigilance clientèle"})
        assert "event: block" in sent.text and "Invented citation" not in sent.text, sent.text
        saved = client.get(base+f"/regulatory-chats/{chat}").json()
        assert len(saved["turns"]) == 1 and saved["turns"][0]["status"] == "completed"
        assert saved["turns"][0]["answer"][0]["citations"][0] in {row["chunk_id"] for row in saved["turns"][0]["sources"]}
        assert all(item["as_of"] == "2025-07-01" for item in saved["turns"][0]["sources"])
        assert client.post(base+f"/regulatory-chats/{chat}/answer", json={"regenerate":True}).text.count("event: block") == 1
        assert len(client.get(base+f"/regulatory-chats/{chat}").json()["turns"]) == 1
        assert client.post(base+f"/regulatory-chats/{chat}/rename", json={"title":"Due diligence"}).json()["title"] == "Due diligence"
        alert = next(item["alert_id"] for item in data["demo"] if item["alert_type"] == "R01")
        assert client.get(base+f"/alerts/{alert}").status_code == 200
        customer = client.get(base+f"/alerts/{alert}").json()["alert"]["customer_id"]
        assert client.get(base+f"/customers/{customer}").json()["monthly_flows"]
        assert client.get(base+"/directory/transactions?limit=3").json()["total"] == 100_000
        assert client.get(base+"/directory/documents?limit=3").json()["total"] == 4000

        assert client.post(base+"/login",json={"username":"admin","password":"signed-test-administrator"}).status_code == 200
        admin = client.cookies.get("dz_session")
        assert client.get(base+f"/regulatory-chats/{chat}").status_code == 404
        assert "text/csv" in client.get(base+"/transactions/export?minimum=1").headers["content-type"]
        launched = client.post(base+"/investigations",json={"alert_id":alert,"new_run":True})
        assert launched.status_code == 202
        case = launched.json()["id"]
        client.cookies.clear()
        client.cookies.set("dz_session", analyst, path="/api")
        assert client.get(base+f"/investigations/{case}").status_code == 404
        assert client.get(base+f"/investigations/{case}/events").status_code == 404
        assert client.post(base+f"/investigations/{case}/review",json={"version":1,"disposition":"reviewed","notes":"No"}).status_code == 404

        client.cookies.clear()
        client.cookies.set("dz_session", admin, path="/api")
        state = client.get(base+f"/investigations/{case}").json()
        assert state["status"] == "awaiting_review", state["events"]
        assert state["evidence"] and state["report"]["version"] == 1
        assert all(item["fact"]["verification_event"] for item in state["evidence"])
        assert state["summary"]["draft"]["facts"] and state["summary"]["usage"]["llm_calls"] >= 6
        plan = client.get(base+f"/investigations/{case}/plan")
        assert plan.status_code == 200, plan.text
        assert plan.json()["plan_history"][0]["kind"] == "plan.created"
        assert plan.json()["completed"] > 0
        assert not plan.json()["human_review_completed"]
        assert client.get(base+f"/investigations/{case}/hypotheses").json()[0]["checks"]
        assert client.get(base+f"/investigations/{case}/related-cases").status_code == 200
        snapshot = client.get(base+f"/investigations/{case}/snapshot", params={"cutoff": state["cutoff"]})
        assert snapshot.status_code == 200 and not snapshot.json()["evidence"]
        fact_id = state["evidence"][0]["fact"]["id"]
        rechecked = client.post(base+f"/investigations/{case}/evidence/{fact_id}/verify")
        assert rechecked.status_code == 200, rechecked.text
        history = client.get(base+f"/investigations/{case}/evidence/{fact_id}/verification-history").json()
        assert history[0]["payload"]["result"] == rechecked.json()

        assert {item["payload"]["agent"] for item in state["events"] if item["kind"] == "agent.finished"} == {
            "supervisor", "customer", "transaction", "compliance", "verify", "report"}
        assert client.get(base+"/documents/DZ-DOC-0000077/pdf").content.startswith(b"%PDF")
        stream = client.get(base+f"/investigations/{case}/events")
        assert "text/event-stream" in stream.headers["content-type"]
        assert "agent.started" in stream.text and "tool.finished" in stream.text and "event: settled" in stream.text
        assert any(item["payload"].get("execution_id") and item["payload"].get("arguments")
                   for item in state["events"] if item["kind"] == "tool.finished")
        assert any(item["payload"].get("output") for item in state["events"] if item["kind"] == "agent.finished")
        assert client.post(base+f"/investigations/{case}/recover").status_code == 202
        fact = state["evidence"][0]["fact"]["id"]
        verified = client.post(base+f"/investigations/{case}/evidence/{fact}/verify",json={})
        assert verified.json()["data"]["verification_status"] == "verified"
        graph = client.get(base+f"/graph/{alert}?case_id={case}").json()
        assert graph["data"]["cytoscape"]["edges"]
        assert client.get(base+"/regulations?q=vigilance").status_code == 200
        from pypdf import PdfReader
        draft_pdf = PdfReader(BytesIO(client.get(base+f"/reports/{case}/pdf").content))
        assert "DRAFT" in draft_pdf.pages[0].extract_text()
        draft_text = " ".join(" ".join(page.extract_text().split()) for page in draft_pdf.pages)
        for phrase in ("account-specific threshold", "DZD 158,158.17", "+271.7%", "Observation:", "Baseline:",
                       "attempts across", "External flow is not profit", "retained scoped slice",
                       "Regulatory passage translation unavailable", "Contradictory evidence",
                       "Investigation conclusion", "Recommended next steps"):
            assert phrase in draft_text
        failed_translation = client.post(base+f"/reports/{case}/language", json={"language":"fr"})
        assert failed_translation.status_code == 503
        assert len(client.get(base+f"/reports/{case}").json()["items"]) == 1
        edit = client.post(base+f"/reports/{case}",json={"version":1,"title":"R01 draft","observations":"Analyst notes",
            "sections":{"financial_findings":"Analyst-provided text"}})
        assert edit.json()["version"] == 2 and edit.json()["sections"]["financial_findings"] == "Analyst-provided text"
        assert "inline" in client.get(base+f"/reports/{case}/pdf?version=2&preview=true").headers["content-disposition"]
        restore = client.post(base+f"/reports/{case}",json={"version":2,"title":"temporary","restore_original":True})
        assert restore.json()["version"] == 3 and restore.json()["sections"] == {}
        edit = client.post(base+f"/reports/{case}",json={"version":3,"title":"Edited again",
                           "sections":{"financial_findings":"Analyst-provided text"}})
        assert edit.json()["version"] == 4
        assert client.post(base+f"/investigations/{case}/review",json={
            "version":1,"disposition":"reviewed","notes":"Stale review"}).status_code == 409
        review = client.post(base+f"/investigations/{case}/review",json={
            "version":4,"disposition":"reviewed","notes":"Validated by authenticated reviewer."})
        assert review.status_code == 200, review.text
        assert client.get(base+f"/investigations/{case}").json()["status"] == "reviewed"
        approved_pdf = PdfReader(BytesIO(client.get(base+f"/reports/{case}/pdf?version=5").content))
        assert "HUMAN REVIEWED" in approved_pdf.pages[0].extract_text()
        assert "Unverified analyst text" in "\n".join(page.extract_text() for page in approved_pdf.pages)
        assert client.get(base+"/audit?kind=human").json()["total"] == 1
        replay = client.post(base+f"/investigations/{case}/replay", json={"cutoff": state["cutoff"]})
        assert replay.status_code == 202, replay.text
        replay_id = replay.json()["id"]
        assert replay_id != case
        replayed = client.get(base+f"/investigations/{replay_id}").json()
        assert replayed["status"] == "awaiting_review", replayed["events"]
        assert replayed["cutoff"] == state["cutoff"]
        matches = client.get(base+f"/investigations/{replay_id}/related-cases").json()
        assert any(item["id"] == case and "account" in item["shared"] for item in matches)
        assert client.get(base+f"/investigations/{case}").json()["status"] == "reviewed"
        assert client.post(base+"/logout").status_code == 200
        assert client.get(base+"/session").status_code == 401
