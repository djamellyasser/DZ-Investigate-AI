from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

from app.portal import api
from app.portal.auth import Principal


def test_authenticated_event_poll_reads_only_persisted_events_after_cursor(monkeypatch):
    case_id = uuid4()
    user = Principal(username="analyst", role="analyst", name="Analyst")
    expected = [{"seq": 12, "kind": "agent.started", "payload": {"agent": "verify"}}]
    monkeypatch.setattr(api, "visible", lambda request, identifier, identity: {"id": identifier})

    @contextmanager
    def connection(_request):
        yield object()

    monkeypatch.setattr(api, "database", connection)
    monkeypatch.setattr(api, "accessible", lambda conn, identifier, identity: {"status": "running"})

    def read_events(conn, statement, **params):
        assert params == {"id": case_id, "after": 11, "limit": 100}
        assert "seq>:after" in statement
        return expected

    monkeypatch.setattr(api, "query", read_events)
    result = api.stream(SimpleNamespace(), case_id, user, poll=True, after=11)
    assert result == {"events": expected, "status": "running"}
