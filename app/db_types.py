"""Column types that store the same values on SQLite and Postgres."""
from datetime import timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.types import TypeDecorator


class CleanString(TypeDecorator):
    """Drops null characters, which PDF text can contain and Postgres rejects."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.replace("\x00", "") if isinstance(value, str) else value


class CleanText(CleanString):
    impl = Text
    cache_ok = True


class UtcDateTime(TypeDecorator):
    """Stores UTC without a timezone, whatever timezone the database server uses."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
