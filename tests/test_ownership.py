"""One visitor must never reach another visitor's data, and keys stay server-side."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.memory_extraction import MemoryExtraction
from app.models import Memory, Message, User
from app.ownership import SESSION_COOKIE


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def alice():
    """A visitor with a conversation, a memory, a resume and a job."""
    client = TestClient(app)
    fact = MemoryExtraction(action="STORE", memory_type="semantic", content="Alice fact")
    with patch("app.services.agent.call_llm", return_value="ok"), \
         patch("app.routers.chat.extract_memory", return_value=fact):
        client.conversation_id = client.post("/chat", json={"message": "hi"}).json()["conversation_id"]
    client.resume_id = client.post("/matcher/save-resume", json={"resume_text": "Alice resume"}).json()["id"]
    client.job_id = client.post("/jobs", json={"company": "Acme", "role_title": "Dev"}).json()["id"]
    client.memory_id = client.get("/memories").json()[0]["id"]
    return client


def test_another_visitor_sees_nothing(alice):
    bob = TestClient(app)
    assert bob.get("/memories").json() == []
    assert bob.get("/jobs").json() == []
    assert bob.get("/jobs/due-followups").json() == []
    assert bob.get("/matcher/resumes").json() == []
    assert bob.get("/matcher/resume").json()["has_resume"] is False


def test_another_visitor_cannot_use_record_ids(alice):
    bob = TestClient(app)
    attempts = [
        bob.get(f"/chat/{alice.conversation_id}"),
        bob.post("/chat", json={"message": "hi", "conversation_id": alice.conversation_id}),
        bob.patch(f"/memories/{alice.memory_id}", json={"content": "changed"}),
        bob.delete(f"/memories/{alice.memory_id}"),
        bob.patch(f"/jobs/{alice.job_id}", json={"status": "rejected"}),
        bob.delete(f"/jobs/{alice.job_id}"),
        bob.delete(f"/matcher/resumes/{alice.resume_id}"),
        bob.post("/ats/check", json={"resume_id": alice.resume_id}),
        bob.post("/outreach/parse-jd", json={"text": "Hiring a dev", "resume_id": alice.resume_id}),
    ]
    assert [r.status_code for r in attempts] == [404] * len(attempts)
    assert alice.get("/memories").json()[0]["content"] == "Alice fact"
    assert len(alice.get("/jobs").json()) == 1


def test_claiming_someone_elses_user_id_does_nothing(alice):
    with SessionLocal() as db:
        alice_id = db.query(User).first().external_id
    bob = TestClient(app)
    assert bob.get("/memories", params={"user_external_id": alice_id}).json() == []


def test_session_cookie_is_private_and_only_its_hash_is_stored():
    client = TestClient(app)
    header = client.get("/app", headers={"x-forwarded-proto": "https"}).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header and "secure" in header

    local = TestClient(app)
    local.get("/memories")
    with SessionLocal() as db:
        assert local.cookies[SESSION_COOKIE] not in db.query(User).one().external_id


def test_delete_my_data_removes_only_mine(alice):
    bob = TestClient(app)
    bob.post("/jobs", json={"company": "Bobco", "role_title": "Dev"})
    assert alice.delete("/session").status_code == 204
    with SessionLocal() as db:
        assert db.query(Memory).count() == 0
        assert db.query(Message).count() == 0
        assert db.query(User).count() == 1
    assert len(bob.get("/jobs").json()) == 1


def test_api_keys_cannot_be_changed_over_http():
    client = TestClient(app)
    assert client.post("/api/settings", json={"groq_api_key": "stolen"}).status_code == 405
    assert "stolen" not in client.get("/api/settings").text
