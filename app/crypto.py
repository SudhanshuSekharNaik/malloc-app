"""Encrypted text columns, used for Gmail tokens."""
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.config import settings

logger = logging.getLogger("memora.crypto")


class EncryptedText(TypeDecorator):
    """Encrypts on write and decrypts on read, using TOKEN_ENCRYPTION_KEY."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Optional[str], dialect) -> Optional[str]:
        if value is None:
            return None
        return Fernet(settings.token_encryption_key).encrypt(value.encode()).decode()

    def process_result_value(self, value: Optional[str], dialect) -> Optional[str]:
        if value is None:
            return None
        try:
            return Fernet(settings.token_encryption_key).decrypt(value.encode()).decode()
        except (InvalidToken, ValueError):
            # Saved before encryption, or the key changed: reconnect Gmail.
            logger.warning("A stored token could not be decrypted")
            return None
