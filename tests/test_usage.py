"""Daily AI limits, request size, and switching off the large local models."""
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import AiUsage
from app.usage import NETWORK_SHARE


@pytest.fixture(autouse=True)
def clean():
    def clear():
        with SessionLocal() as db:
            db.query(AiUsage).delete()
            db.commit()
    clear()
    yield
    clear()


def chat(client):
    with patch("app.services.agent.call_llm", return_value="Hi"), patch("app.memory_extraction.call_llm", return_value=json.dumps({"action": "ignore"})):
        return client.post("/chat", json={"message": "hello"})


def test_a_visitor_is_stopped_at_the_daily_limit(monkeypatch):
    monkeypatch.setattr(settings, "ai_requests_per_day", 2)
    client = TestClient(app)
    assert [chat(client).status_code for _ in range(3)] == [200, 200, 429]
    assert "midnight UTC" in chat(client).json()["detail"]
    assert client.get("/memories").status_code == 200


def test_clearing_cookies_does_not_reset_the_network(monkeypatch):
    monkeypatch.setattr(settings, "ai_requests_per_day", 1)
    codes = [chat(TestClient(app)).status_code for _ in range(NETWORK_SHARE + 1)]
    assert codes == [200] * NETWORK_SHARE + [429]


def test_earlier_days_are_deleted_and_no_address_is_stored(monkeypatch):
    monkeypatch.setattr(settings, "ai_requests_per_day", 5)
    with SessionLocal() as db:
        db.add(AiUsage(day="2020-01-01", who="user:old", used=99))
        db.commit()
    chat(TestClient(app))
    with SessionLocal() as db:
        rows = db.query(AiUsage).all()
    assert len(rows) == 2 and all(r.day > "2020-01-01" and "testclient" not in r.who for r in rows)


def test_no_limit_by_default():
    client = TestClient(app)
    assert {chat(client).status_code for _ in range(4)} == {200}


def test_every_endpoint_that_asks_the_ai_is_limited(monkeypatch):
    monkeypatch.setattr(settings, "ai_requests_per_day", 1)
    client = TestClient(app)
    chat(client)
    for path in ("/interview/questions", "/interview/feedback", "/outreach/parse-jd", "/api/outreach/draft-email", "/outreach/draft",
                 "/reach/find", "/reach/draft", "/reach/follow-up/x/draft", "/api/chat"):
        assert client.post(path, json={}).status_code == 429, path


def test_large_requests_are_refused():
    resp = TestClient(app).post("/ats/check-file", files={"file": ("a.pdf", b"x" * (11 * 1024 * 1024))})
    assert resp.status_code == 413 and "10 MB" in resp.json()["detail"]


def test_large_models_are_never_loaded_when_turned_off(monkeypatch):
    monkeypatch.setattr(settings, "local_models", False)
    with patch("app.routers.media.transcribe", side_effect=AssertionError("loaded")):
        assert TestClient(app).post("/media/transcribe", files={"file": ("a.wav", b"x")}).status_code == 503
    assert TestClient(app).get("/api/settings").json()["local_models"] is False
