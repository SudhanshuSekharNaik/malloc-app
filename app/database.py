"""
Database engine + session management.

Stage 1 scope: users / conversations / messages only.
Long-term memory tables (memories, memory_versions) are introduced in
Stage 4 — do not add them here early, per the "don't over-engineer the
first version" rule.
"""
import re

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings


def normalise_database_url(url: str) -> str:
    """Hosts hand out postgres:// URLs; SQLAlchemy needs the driver named."""
    return re.sub(r"^postgres(?:ql)?://", "postgresql+psycopg://", url)


database_url = normalise_database_url(settings.database_url)
if database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    connect_args = {"prepare_threshold": None}  # works with connection poolers such as PgBouncer

# pool_pre_ping replaces connections that a sleeping database has dropped.
# hide_parameters keeps user data out of error logs.
engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a request-scoped DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
