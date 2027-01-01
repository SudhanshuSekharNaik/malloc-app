"""
Central configuration for malloc().

Stage 1 note: everything here is deliberately minimal. Do not add
memory-related settings until Stage 3+ actually needs them.
"""
from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    # "groq" (free, no billing) or "anthropic" (paid, needs billing on console.anthropic.com)
    llm_provider: str = "groq"

    anthropic_api_key: str = ""
    memora_model: str = "claude-sonnet-5"

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    agent_model: str = "openai/gpt-oss-120b"
    memory_model: str = "openai/gpt-oss-20b"  # each model has its own limit, so this leaves more for answers
    groq_tokens_per_minute: int = 7500  # the free plan allows 8,000 per model

    # How many times a day one visitor may ask the AI. 0 means no limit, which suits your own computer.
    ai_requests_per_day: int = 0
    render: bool = False  # Render sets this itself. It tells which proxy header can be trusted.

    # Voice, image captions and the email style check load models that need about 2 GB of memory.
    local_models: bool = True

    # Use a hosted Postgres URL in production: free hosts wipe local SQLite files.
    database_url: str = "sqlite:///./memora.db"

    # Rank memories with an embedding model once there are more than fit in the prompt.
    semantic_memory: bool = True

    # Encrypts stored Gmail tokens. Gmail stays off until this is set.
    token_encryption_key: str = ""

    # Google OAuth2 Credentials (for Gmail API integration with gmail.send scope)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/outreach/gmail/callback"


    @property
    def gmail_enabled(self) -> bool:
        try:
            Fernet(self.token_encryption_key)
        except ValueError:  # missing or malformed key
            return False
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())


settings = Settings()
