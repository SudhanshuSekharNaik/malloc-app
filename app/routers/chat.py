import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import LLMBusyError, LLMError
from app.memory_extraction import extract_memory, ExtractionError
from app.memory_retrieval import format_memories, get_relevant_memories
from app.models import User, Conversation, Message, Memory
from app.ownership import get_current_user, get_owned
from app.usage import limit_ai
from app.schemas import ChatRequest, ChatResponse, ConversationOut
from app.services.agent import run_agent
from app.services.agent_actions import Context

logger = logging.getLogger("memora.chat")
router = APIRouter(prefix="/chat", tags=["chat"])

MAX_PERSONAL_MESSAGE = 1500


@router.post("", response_model=ChatResponse, dependencies=[Depends(limit_ai)])
def chat(
    payload: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ChatResponse:
    conversation = None
    history = []
    if payload.conversation_id:
        conversation = get_owned(db, Conversation, payload.conversation_id, user, "Conversation")
        history = [{"role": m.role, "content": m.content} for m in conversation.messages]
    history.append({"role": "user", "content": payload.message})
    asked_at = datetime.now(timezone.utc)

    known_facts = format_memories(get_relevant_memories(db, user, payload.message))
    asked_before = [m["content"] for m in history[:-1] if m["role"] == "user"]
    try:
        answer = run_agent(Context(db, user, payload.message, asked_before, known_facts), history, known_facts)
    except LLMBusyError as exc:
        raise HTTPException(503, "The free AI limit has been reached. Try again in a few minutes.") from exc
    except LLMError as exc:
        logger.error("Chat request failed: %s", exc)
        raise HTTPException(status_code=502, detail="The assistant is temporarily unavailable") from exc

    # Written only now: an open write while the LLM works would lock SQLite for everyone.
    if conversation is None:
        conversation = Conversation(user_id=user.id)
        db.add(conversation)
        db.flush()
    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message, created_at=asked_at))
    db.add(Message(conversation_id=conversation.id, role="assistant", content=answer.text))
    db.commit()

    if len(payload.message) <= MAX_PERSONAL_MESSAGE:  # a long paste is a job post, not facts about the user
        _try_extract_and_store_memory(db, user, conversation, payload.message, answer.text, known_facts)

    return ChatResponse(conversation_id=conversation.id, reply=answer.text, steps=answer.steps)


def _try_extract_and_store_memory(
    db: Session, user: User, conversation: Conversation, user_message: str, assistant_reply: str,
    known_facts: str,
) -> None:
    """
    Best-effort. Extraction failures are logged and swallowed - the
    chat response has already been returned to the user by the time
    this runs, and it must never turn a successful chat turn into a
    failed request.
    """
    try:
        result = extract_memory(user_message, assistant_reply, known_facts)
    except ExtractionError as exc:
        logger.warning("Memory extraction skipped: %s", exc)
        return

    if result.action != "STORE":
        return
    if not result.content or result.memory_type is None:
        logger.warning("Extractor said STORE but content/memory_type missing: %s", result)
        return

    saved = db.query(Memory.content).filter(Memory.user_id == user.id, Memory.status == "active")
    if result.content.strip().lower() in {content.strip().lower() for (content,) in saved}:
        return

    memory = Memory(
        user_id=user.id,
        memory_type=result.memory_type,
        content=result.content,
        importance=result.importance if result.importance is not None else 0.5,
        confidence=result.confidence if result.confidence is not None else 0.5,
        source_conversation_id=conversation.id,
    )
    db.add(memory)
    db.commit()
    logger.info("Stored a %s memory", result.memory_type)


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Conversation:
    return get_owned(db, Conversation, conversation_id, user, "Conversation")
