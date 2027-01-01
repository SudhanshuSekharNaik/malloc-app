"""
Chooses which saved memories the chatbot sees.

One person's memories are short and few, so up to MAX_MEMORIES all go into the
prompt: nothing can be missed. Beyond that, they are ranked by meaning with
MiniLM embeddings, or by importance when SEMANTIC_MEMORY is off (the embedding
model may not fit in a small free server) or the model fails to load.
"""
import logging
from functools import lru_cache

import numpy as np
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Memory, User

logger = logging.getLogger("memora.memory_retrieval")

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
MAX_MEMORIES = 50


@lru_cache(maxsize=1)
def _get_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL_NAME)


@lru_cache(maxsize=5000)
def embed_text(text: str) -> np.ndarray:
    return _get_embedder().encode([text], normalize_embeddings=True)[0]


def get_relevant_memories(db: Session, user: User, query: str) -> list[Memory]:
    """Returns the chosen memories, oldest first."""
    memories = (
        db.query(Memory)
        .filter(Memory.user_id == user.id, Memory.status == "active")
        .order_by(Memory.importance.desc(), Memory.updated_at.desc())
        .all()
    )
    if len(memories) > MAX_MEMORIES:
        if settings.semantic_memory:
            try:
                scores = np.stack([embed_text(m.content) for m in memories]) @ embed_text(query)
                memories = [memories[i] for i in np.argsort(-scores, kind="stable")]
            except Exception as exc:  # model download or memory trouble must not break chat
                logger.warning("Semantic ranking unavailable, using importance: %s", exc)
        memories = memories[:MAX_MEMORIES]
    return sorted(memories, key=lambda m: m.updated_at)


def format_memories(memories: list[Memory]) -> str:
    return "\n".join(f"- ({m.updated_at:%Y-%m-%d}) {m.content}" for m in memories)
