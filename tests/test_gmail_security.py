"""Gmail connection: state check, encrypted tokens, expiry and honest attachments."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.database import Base, SessionLocal, engine, normalise_database_url
from app.main import app
from app.models import UserGmailToken, UserResume
from app.services.email_outreach import check_email_fabrications, refresh_access_token_if_needed

TOKENS = {"access_token": "secret-access", "refresh_token": "secret-refresh", "email": "me@example.com",
          "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)}


@pytest.fixture(autouse=True)
def gmail_server():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with patch.object(settings, "google_client_id", "id"), patch.object(settings, "google_client_secret", "secret"):
        yield


def connect(client):
    url = client.get("/outreach/gmail/connect").json()["auth_url"]
    return parse_qs(urlparse(url).query)["state"][0]


def test_connect_stores_encrypted_tokens_that_can_be_used():
    client = TestClient(app, base_url="http://localhost:8000")
    with patch("app.routers.outreach.exchange_oauth_code", return_value=TOKENS):
        assert client.get("/outreach/gmail/callback", params={"code": "c", "state": connect(client)}).status_code == 200
    assert client.get("/outreach/gmail/status").json()["connected"] is True
    with SessionLocal() as db:
        raw = db.execute(text("SELECT access_token, refresh_token FROM user_gmail_tokens")).one()
        assert "secret" not in "".join(raw)
        # Used to crash comparing a stored expiry with the current time
        assert refresh_access_token_if_needed(db.query(UserGmailToken).one(), db) == "secret-access"


def test_callback_from_another_browser_is_rejected():
    state = connect(TestClient(app, base_url="http://localhost:8000"))
    with patch("app.routers.outreach.exchange_oauth_code", return_value=TOKENS) as exchange:
        assert TestClient(app, base_url="http://localhost:8000").get("/outreach/gmail/callback", params={"code": "c", "state": state}).status_code == 400
    exchange.assert_not_called()


def test_callback_escapes_url_text():
    page = TestClient(app, base_url="http://localhost:8000").get("/outreach/gmail/callback", params={"error": "<script>alert(1)</script>"})
    assert "<script>alert" not in page.text


def test_gmail_is_off_without_an_encryption_key():
    with patch.object(settings, "token_encryption_key", ""):
        assert TestClient(app, base_url="http://localhost:8000").get("/outreach/gmail/connect").json()["auth_url"] is None


def test_resume_text_is_not_attached_as_a_pdf(login):
    client = TestClient(app, base_url="http://localhost:8000")
    with SessionLocal() as db:
        user = login(client, db)
        resume = UserResume(user_id=user.id, title="CV", file_name="my_cv.pdf", resume_text="Python")
        db.add_all([resume, UserGmailToken(user_id=user.id, access_token="a")])
        db.commit()
        resume_id = resume.id
    with patch("app.routers.outreach.send_gmail_message", return_value={"message_id": "1"}) as send:
        resp = client.post("/outreach/send", json={"to_email": "hr@example.com", "subject": "Hi", "body": "Hello",
                                                   "attach_resume_id": resume_id})
    assert resp.status_code == 200
    assert send.call_args.kwargs["attachment_filename"] == "my_cv.txt"


def test_skill_only_in_the_job_post_is_flagged():
    flags = check_email_fabrications("I have built Docker and Java apps.", "JavaScript developer", "Needs Docker")
    assert {f["term"] for f in flags} == {"Docker", "Java"}
    assert "job post" in next(f["reason"] for f in flags if f["term"] == "Docker")


@pytest.mark.parametrize("url", ["postgres://u:p@h/db", "postgresql://u:p@h/db"])
def test_hosted_postgres_urls_get_the_right_driver(url):
    assert normalise_database_url(url) == "postgresql+psycopg://u:p@h/db"
