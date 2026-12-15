import json
import os
from contextlib import nullcontext
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.session import build_engine, check_database
from app.main import create_app
from app.services.llm.base import Message
from app.services.llm.groq import GroqService


@pytest.fixture
def settings():
    return Settings(
        _env_file=None, app_name="DZ-Investigate AI", app_version="0.1.0",
        groq_api_key="", llm_model="openai/gpt-oss-20b",
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


def test_backend_health(client):
    assert client.get("/api/health").json() == {"status": "operational"}
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert "/api/health/llm" in client.get("/openapi.json").json()["paths"]


def test_configuration(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:5174"]')
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db:secret@localhost:5432/dz_investigate")
    configured = Settings(_env_file=None)
    assert configured.llm_model == "openai/gpt-oss-120b"
    assert configured.cors_origins == ["http://localhost:5174"]
    assert configured.sqlalchemy_url().database == "dz_investigate"
    assert "secret" not in repr(configured)


def test_info(client):
    info = client.get("/api/info").json()
    assert info["name"] == "DZ-Investigate AI"
    assert info["version"] == "0.1.0"
    assert info["phase"] == 0
    assert info["llm"] == {
        "provider": "groq", "model": "openai/gpt-oss-20b", "configured": False, "status": "not_configured",
    }


def test_database_health_executes_select(client):
    engine = Mock()
    connection = Mock()

    engine.connect.return_value = nullcontext(connection)
    client.app.state.engine = engine
    assert client.get("/api/health/database").json() == {"status": "operational"}
    assert str(connection.execute.call_args.args[0]) == "SELECT 1"


def test_database_failure_is_redacted(client):
    engine = Mock()
    engine.connect.side_effect = OperationalError(None, None, RuntimeError("private detail"))
    client.app.state.engine = engine
    response = client.get("/api/health/database")
    assert response.status_code == 503
    assert response.json()["code"] == "database_unavailable"
    assert "private detail" not in response.text


def test_missing_groq_api_key(client):
    response = client.post("/api/health/llm")
    assert response.status_code == 503
    assert response.json()["code"] == "not_configured"
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize(("provider_status", "status", "code"), [
    (401, 502, "authentication_failed"), (404, 503, "model_unavailable"),
    (429, 429, "rate_limited"), (500, 503, "provider_unavailable"),
    (400, 502, "invalid_request"), (408, 504, "network_timeout"),
])
def test_groq_api_failure(client, settings, provider_status, status, code):
    configured = settings.model_copy(update={"groq_api_key": SecretStr("test-key")})
    with httpx.Client(transport=httpx.MockTransport(
        lambda _: httpx.Response(provider_status, json={"error": "private detail"}),
    )) as upstream:
        client.app.state.llm = GroqService(configured, upstream)
        response = client.post("/api/health/llm")
    assert response.status_code == status
    assert response.json()["code"] == code
    assert "private detail" not in response.text


def test_groq_initialization_and_success(settings):

    settings = settings.model_copy(update={"groq_api_key": SecretStr("test-key")})
    payloads = []

    def respond(request):
        assert request.headers["Authorization"] == "Bearer test-key"
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    with TestClient(create_app(settings)) as client, httpx.Client(
        transport=httpx.MockTransport(respond),
    ) as upstream:
        service = GroqService(settings, upstream)
        assert client.app.state.llm.configured and service.configured
        client.app.state.llm = service
        assert client.get("/api/info").json()["llm"]["configured"]
        assert payloads == []
        assert client.post("/api/health/llm").json()["status"] == "operational"
        assert service.generate([Message("user", "Hello")]) == "OK"

    assert payloads[0]["max_completion_tokens"] == 128
    assert payloads[1]["max_completion_tokens"] == settings.llm_max_completion_tokens


@pytest.mark.integration
def test_postgresql_integration(settings):
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        settings = settings.model_copy(update={"database_url": SecretStr(url)})
    elif os.getenv("RUN_POSTGRES_INTEGRATION") == "1":
        settings = Settings()
    else:
        pytest.skip("Set TEST_DATABASE_URL or RUN_POSTGRES_INTEGRATION=1")
    engine = build_engine(settings)
    try:
        check_database(engine)
        with engine.connect() as connection:
            assert connection.execute(text(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
            )).scalar_one()
        with TestClient(create_app(settings)) as client:
            assert client.get("/api/health/database").json() == {"status": "operational"}
    finally:
        engine.dispose()


def test_existing_compose_dsn_works_in_both_modes():
    settings = Settings(
        _env_file=None, postgres_host=None, postgres_port=None,
        database_url="postgresql+psycopg://user:pass@database:5432/db",
    )
    assert settings.sqlalchemy_url().host == "localhost"
    compose = settings.model_copy(update={"postgres_host": "database", "postgres_port": 5432})
    assert compose.sqlalchemy_url().host == "database"
    assert compose.sqlalchemy_url().port == 5432


def test_groq_timeout(client, settings):
    def timeout(request):
        raise httpx.ReadTimeout("private detail", request=request)

    configured = settings.model_copy(update={"groq_api_key": SecretStr("test-key")})
    with httpx.Client(transport=httpx.MockTransport(timeout)) as upstream:
        client.app.state.llm = GroqService(configured, upstream)
        response = client.post("/api/health/llm")
    assert response.status_code == 504
    assert response.json()["code"] == "network_timeout"
    assert response.json()["status"] == "unavailable"
    assert "private detail" not in response.text
