"""Shared test setup. Runs before any test module imports the app."""
import os
import secrets

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_memora.db")
os.environ["TOKEN_ENCRYPTION_KEY"] = "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE="  # test-only key

import pytest

from app.config import settings
from app.models import User
from app.ownership import SESSION_COOKIE, external_id_for

# A developer's .env may hold real keys or other models. Tests use the defaults, and never spend real quota.
for name, field in type(settings).model_fields.items():
    if name not in ("database_url", "token_encryption_key"):
        setattr(settings, name, field.get_default(call_default_factory=True))
settings.semantic_memory = True
os.environ.pop("GROQ_API_KEY", None)


@pytest.fixture
def login():
    """Creates a user and signs the given test client in as them."""
    def _login(client, db) -> User:
        token = secrets.token_urlsafe(32)
        user = User(external_id=external_id_for(token))
        db.add(user)
        db.commit()
        client.cookies.set(SESSION_COOKIE, token)
        return user
    return _login


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Tests must give the same result with or without internet access."""
    def no_network(*args, **kwargs):
        raise OSError("network is disabled in tests")
    monkeypatch.setattr("socket.getaddrinfo", no_network)
