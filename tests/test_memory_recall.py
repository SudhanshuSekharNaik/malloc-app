"""The chatbot must actually use what it saved."""
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import memory_retrieval
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.main import app
from app.memory_extraction import MemoryExtraction
from app.models import Memory

IGNORE = MemoryExtraction(action="IGNORE")


def fact(content):
    return MemoryExtraction(action="STORE", memory_type="semantic", content=content)


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def say(client, message, extracted=IGNORE):
    """Sends a message in a new conversation and returns the system prompt the LLM got."""
    with patch("app.services.agent.call_llm", return_value="ok") as llm, \
         patch("app.routers.chat.extract_memory", return_value=extracted):
        assert client.post("/chat", json={"message": message}).status_code == 200
    return llm.call_args.kwargs["system"]


def test_new_chat_remembers_an_earlier_chat():
    client = TestClient(app)
    say(client, "I prefer remote roles", fact("Prefers remote roles"))
    assert "Prefers remote roles" in say(client, "What roles do I prefer?")
    assert "Prefers remote roles" not in say(TestClient(app), "What roles do I prefer?")


def test_deleted_memory_is_forgotten():
    client = TestClient(app)
    say(client, "I prefer remote roles", fact("Prefers remote roles"))
    client.delete(f"/memories/{client.get('/memories').json()[0]['id']}")
    assert "Prefers remote roles" not in say(client, "What roles do I prefer?")


def test_same_fact_is_saved_once():
    client = TestClient(app)
    say(client, "I use Python", fact("Uses Python"))
    say(client, "I use Python", fact("uses python "))
    assert len(client.get("/memories").json()) == 1


def add_memories(client, login, count):
    with SessionLocal() as db:
        user = login(client, db)
        for i in range(count):
            db.add(Memory(user_id=user.id, memory_type="semantic", content=f"fact-{i:03}.",
                          importance=0.1 if i == 0 else 0.5, confidence=1))
        db.commit()


@pytest.mark.parametrize("semantic,expected", [(True, True), (False, False)])
def test_large_memory_is_ranked_by_meaning(login, semantic, expected):
    client = TestClient(app)
    add_memories(client, login, memory_retrieval.MAX_MEMORIES + 1)
    vectors = lambda text: np.array([1.0, 0.0] if text in ("the question", "fact-000.") else [0.0, 1.0])
    with patch.object(memory_retrieval, "embed_text", side_effect=vectors), \
         patch.object(settings, "semantic_memory", semantic):
        system = say(client, "the question")
    assert ("fact-000." in system) is expected
    assert system.count("fact-") == memory_retrieval.MAX_MEMORIES


def test_chat_survives_a_missing_embedding_model(login):
    client = TestClient(app)
    add_memories(client, login, memory_retrieval.MAX_MEMORIES + 1)
    with patch.object(memory_retrieval, "embed_text", side_effect=RuntimeError("no model")):
        assert say(client, "hello").count("fact-") == memory_retrieval.MAX_MEMORIES
