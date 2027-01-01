"""Lets a visitor erase everything stored for their browser session."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Conversation, JobApplication, JobMatch, Memory, Message, TailoredResumeFile, User, UserGmailToken, UserResume,
    WatchedCompany, OutreachMessage,
)
from app.ownership import SESSION_COOKIE, get_current_user

router = APIRouter(prefix="/session", tags=["session"])


@router.delete("", status_code=204)
def delete_my_data(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    conversation_ids = db.query(Conversation.id).filter(Conversation.user_id == user.id)
    db.query(Message).filter(Message.conversation_id.in_(conversation_ids)).delete(synchronize_session=False)
    for model in (Memory, JobApplication, JobMatch, UserResume, UserGmailToken, WatchedCompany, TailoredResumeFile, OutreachMessage,
                  Conversation):
        db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
    db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
    db.commit()
    response.delete_cookie(SESSION_COOKIE)
