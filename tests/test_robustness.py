"""Cases found in review: awkward settings, input and timing that must not break the app."""
import os
import subprocess
import sys
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.llm import LLMError
from app.main import app, remove_unencrypted_gmail_tokens
from app.memory_extraction import MemoryExtraction
from app.models import Conversation, Memory, User, UserGmailToken
from app.services.company_insights import fetch_company_web_data
from app.services.scraper import fetch_job_from_url

IGNORE = MemoryExtraction(action="IGNORE")


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_new_visitor_is_not_blocked_while_a_chat_waits_for_the_llm():
    statuses = []

    def slow_llm(history, **kwargs):
        statuses.append(TestClient(app).get("/memories").status_code)
        return "ok"

    with patch("app.services.agent.call_llm", side_effect=slow_llm), \
         patch("app.routers.chat.extract_memory", return_value=IGNORE):
        assert TestClient(app).post("/chat", json={"message": "hi"}).status_code == 200
    assert statuses == [200]


def test_failed_chat_leaves_nothing_behind():
    with patch("app.services.agent.call_llm", side_effect=LLMError("down")):
        assert TestClient(app).post("/chat", json={"message": "hi"}).status_code == 502
    with SessionLocal() as db:
        assert db.query(Conversation).count() == 0


def test_changing_importance_does_not_make_an_old_fact_look_new(login):
    client = TestClient(app)
    with SessionLocal() as db:
        memory = Memory(user_id=login(client, db).id, memory_type="semantic", content="Lives in Delhi",
                        importance=0.5, confidence=1, updated_at=datetime(2026, 3, 1, tzinfo=timezone.utc))
        db.add(memory)
        db.commit()
        client.patch(f"/memories/{memory.id}", json={"importance": 0.9})
        db.refresh(memory)
        assert (memory.importance, memory.updated_at.year) == (0.9, 2026)
        client.patch(f"/memories/{memory.id}", json={"content": "Lives in Mumbai"})
        db.refresh(memory)
        assert memory.updated_at.date() == datetime.now(timezone.utc).date()


def test_text_with_null_characters_is_saved():
    client = TestClient(app)
    assert client.post("/matcher/save-resume", json={"resume_text": "Py\x00thon"}).status_code == 200
    assert client.get("/matcher/resume").json()["resume_text"] == "Python"
    assert client.post("/jobs", json={"company": "Ac\x00me", "role_title": "Dev"}).json()["company"] == "Acme"


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://169.254.169.254/latest"])
def test_link_fetchers_refuse_private_addresses(url, monkeypatch):
    monkeypatch.undo()  # literal IPs need no internet, and this must fail because of our check
    with patch("httpx.Client.send") as send:
        assert fetch_job_from_url(url).success is False
        assert fetch_company_web_data("Acme", url)[0] == ""
    send.assert_not_called()


def test_checked_address_is_the_one_connected_to():
    from app.services.safe_fetch import fetch_public_page

    answers = [[(0, 0, 0, "", ("93.184.216.34", 443))], [(0, 0, 0, "", ("127.0.0.1", 443))]]
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
        return httpx.Response(200, text="ok")

    with patch("app.services.safe_fetch.socket.getaddrinfo", side_effect=answers):
        fetch_public_page(httpx.Client(transport=httpx.MockTransport(handler)), "https://example.com/job")
    assert seen == [("93.184.216.34", "example.com", "example.com")]


def gmail(**overrides):
    values = {"google_client_id": "id", "google_client_secret": "secret", **overrides}
    return patch.multiple(settings, **values)


def test_invalid_encryption_key_keeps_gmail_off():
    with gmail(token_encryption_key="mysecret"):
        assert TestClient(app).get("/outreach/gmail/connect").json()["configured"] is False


def test_database_errors_do_not_log_values():
    assert engine.hide_parameters is True


def test_gmail_explains_a_localhost_mismatch():
    with gmail(google_redirect_uri="http://localhost:8000/callback"):
        wrong = TestClient(app, base_url="http://127.0.0.1:8000").get("/outreach/gmail/connect").json()
        right = TestClient(app, base_url="http://localhost:8000").get("/outreach/gmail/connect").json()
    assert wrong["auth_url"] is None and "http://localhost:8000" in wrong["message"]
    assert right["auth_url"]


def test_old_plain_text_tokens_are_deleted_and_encrypted_ones_kept():
    with SessionLocal() as db:
        old, new = User(external_id="old"), User(external_id="new")
        db.add_all([old, new])
        db.flush()
        db.add_all([UserGmailToken(user_id=u.id, access_token="a") for u in (old, new)])
        db.flush()
        db.execute(text("UPDATE user_gmail_tokens SET access_token = 'plain' WHERE user_id = :id"), {"id": old.id})
        db.commit()
        remove_unencrypted_gmail_tokens()
        assert [t.user_id for t in db.query(UserGmailToken)] == [new.id]


def test_blank_settings_fall_back_to_defaults():
    env = {**os.environ, "DATABASE_URL": "", "SEMANTIC_MEMORY": ""}
    run = subprocess.run([sys.executable, "-c", "from app.config import settings as s; print(s.database_url)"],
                         env=env, capture_output=True, text=True)
    assert run.stdout.startswith("sqlite"), run.stderr
