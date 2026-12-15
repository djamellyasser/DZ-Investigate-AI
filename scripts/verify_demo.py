#!/usr/bin/env python3
"""Verify real public demo endpoints without printing credentials or session tokens."""
import json
import os
import sys
import time
from http.cookies import SimpleCookie
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.core.config import get_settings  # noqa: E402


def request(opener, url, *, method="GET", data=None, origin=None):
    headers = {"Accept": "application/json, text/html"}
    if origin:
        headers["Origin"] = origin
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers, method=method)
    with opener.open(req, timeout=40) as response:
        raw = response.read()
        content_type = response.headers.get("Content-Type", "")
        return response.status, json.loads(raw) if "json" in content_type else raw.decode("utf-8", "replace"), response.headers


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main(base, *, auth_only=False):
    base = base.rstrip("/")
    settings = get_settings()
    password = settings.demo_analyst_password.get_secret_value()
    require(len(password) >= 12, "DZ_DEMO_ANALYST_PASSWORD is missing or shorter than 12 characters.")
    opener = build_opener()
    origin = base

    status, page, _ = request(opener, base + "/login")
    require(status == 200 and "html" in page.lower(), "Public login page is not reachable.")
    for page_path in ("/", "/dashboard", "/alerts", "/investigations", "/evidence", "/reports"):
        _, spa, _ = request(opener, base + page_path)
        require("html" in spa.lower(), f"Frontend route {page_path} did not return the SPA shell.")
    _, health, _ = request(opener, base + "/api/health")
    require(health.get("status") == "operational", "Public backend health check failed.")
    _, database, _ = request(opener, base + "/api/health/database")
    require(database.get("status") == "operational", "Public PostgreSQL health check failed.")

    payload = json.dumps({"username": "analyst", "password": password}).encode()
    _, user, headers = request(opener, base + "/api/portal/login", method="POST", data=payload, origin=origin)
    require(user.get("username") == "analyst", "Analyst authentication failed.")
    cookie_header = headers.get("Set-Cookie", "")
    parsed = SimpleCookie(); parsed.load(cookie_header)
    cookie = parsed.get("dz_session")
    require(cookie is not None and cookie["secure"] and cookie["httponly"],
            "Authentication cookie is not Secure and HttpOnly.")
    token = cookie.value
    cookie_opener = build_opener()
    # urllib's cookie jar does not send a Secure cookie on a local mock origin. The
    # URL here is HTTPS; explicitly pass the transient token without writing it.
    def private(path, *, method="GET", body=None):
        headers = {"Cookie": "dz_session=" + token, "Origin": origin}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = Request(base + path, data=data, headers=headers, method=method)
        with cookie_opener.open(req, timeout=45) as response:
            return json.loads(response.read())

    session = private("/api/portal/session")
    require(session.get("username") == "analyst", "Session retrieval failed after login.")
    dashboard = private("/api/portal/dashboard")
    require(isinstance(dashboard.get("recent_alerts"), list), "Dashboard endpoint did not return alert data.")
    passages = None
    if not auth_only:
        alerts = private("/api/portal/directory/alerts?page=1&limit=1")
        require(isinstance(alerts.get("items"), list), "Alert directory endpoint failed.")
        configuration = private("/api/portal/settings")
        passages = int(configuration.get("corpus", {}).get("passages", 0))
        require(passages > 0, "The regulatory RAG corpus has no indexed passages.")
        rag = private("/api/portal/regulations?q=customer%20due%20diligence")
        require(isinstance(rag.get("items"), list), "Regulatory retrieval endpoint failed.")

        chat = private("/api/portal/regulatory-chats", method="POST",
                       body={"mode": "contemporary", "language": "en"})
        chat_id = chat["id"]
        try:
            started = private(f"/api/portal/regulatory-chats/{chat_id}/answer?poll=true", method="POST",
                              body={"question": "What do the retrieved texts say about customer due diligence?"})
            turn_id = started["turn_id"]
            turn = None
            for _ in range(50):
                detail = private(f"/api/portal/regulatory-chats/{chat_id}")
                turn = next((item for item in detail["turns"] if item["id"] == turn_id), None)
                if turn and turn["status"] != "generating":
                    break
                time.sleep(2)
            require(turn and turn["status"] == "completed" and turn.get("sources") and turn.get("answer")
                    and not turn.get("error"), "Regulatory RAG retrieval and answer generation did not complete successfully.")
        finally:
            private(f"/api/portal/regulatory-chats/{chat_id}/delete", method="POST", body={})

    req = Request(base + "/api/portal/logout", data=b"{}", method="POST",
                  headers={"Content-Type": "application/json", "Cookie": "dz_session=" + token, "Origin": origin})
    with opener.open(req, timeout=20) as response:
        require(response.status == 200, "Logout request failed.")
    try:
        private("/api/portal/session")
    except HTTPError as exc:
        require(exc.code == 401, "Logout did not invalidate the session.")
    else:
        raise RuntimeError("The session remained valid after logout.")

    return passages


if __name__ == "__main__":
    try:
        if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--auth-only"]):
            raise RuntimeError("Usage: verify_demo.py PUBLIC_HTTPS_URL [--auth-only]")
        main(sys.argv[1], auth_only=len(sys.argv) == 3)
    except (HTTPError, URLError, TimeoutError, RuntimeError, ValueError, KeyError) as exc:
        print(f"Demo verification failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
