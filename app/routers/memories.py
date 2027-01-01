"""View, edit and delete the current user's saved memories."""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.database import get_db
from app.models import User, Memory
from app.ownership import get_current_user, get_owned
from app.schemas import MemoryOut, MemoryUpdate

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=list[MemoryOut])
def list_memories(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Memory]:
    return (
        db.query(Memory)
        .filter(Memory.user_id == user.id, Memory.status == "active")
        .order_by(Memory.created_at.desc())
        .all()
    )


@router.patch("/{memory_id}", response_model=MemoryOut)
def update_memory(
    memory_id: str,
    payload: MemoryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Memory:
    memory = get_owned(db, Memory, memory_id, user, "Memory")

    if payload.content is not None:
        memory.content = payload.content.strip()
    else:
        flag_modified(memory, "updated_at")  # the fact is unchanged, so keep its date
    if payload.importance is not None:
        memory.importance = payload.importance
    if payload.status is not None:
        memory.status = payload.status

    db.commit()
    db.refresh(memory)
    return memory


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memory = get_owned(db, Memory, memory_id, user, "Memory")

    db.delete(memory)
    db.commit()
    return None
