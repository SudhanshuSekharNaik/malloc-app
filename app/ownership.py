"""
Who is asking, and what belongs to them.

Each browser gets a random secret in an HttpOnly cookie, and the database keeps
only its hash. Every endpoint takes its user from here, never from an ID in the
request, so knowing someone's ID gives no access to their data. This is a
private session per browser, not an account: another device starts empty.
"""
import hashlib
import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserResume

SESSION_COOKIE = "malloc_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 365
MIN_TOKEN_LENGTH = 32


def is_https(request: Request) -> bool:
    """Hosts like Render end HTTPS at a proxy and pass the scheme in a header."""
    return request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip() == "https"


def external_id_for(token: str) -> str:
    return "session:" + hashlib.sha256(token.encode()).hexdigest()


def ensure_session(request: Request, response: Response) -> str:
    """Returns this browser's session secret, issuing one when it has none."""
    token = request.cookies.get(SESSION_COOKIE, "")
    if len(token) < MIN_TOKEN_LENGTH:
        token = secrets.token_urlsafe(32)
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True,
                            samesite="lax", secure=is_https(request))
    return token


def get_current_user(request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    external_id = external_id_for(ensure_session(request, response))
    query = db.query(User).filter(User.external_id == external_id)
    user = query.first()
    if user is None:
        try:
            user = User(external_id=external_id)
            db.add(user)
            db.commit()
        except IntegrityError:  # a parallel request created it first
            db.rollback()
            user = query.one()
    return user


def get_owned(db: Session, model, record_id: str, user: User, name: str):
    """Loads a record only if it belongs to the user. Otherwise it looks missing."""
    record = db.query(model).filter(model.id == record_id, model.user_id == user.id).first()
    if record is None:
        raise HTTPException(status_code=404, detail=f"{name} not found")
    return record


def get_primary_resume(db: Session, user: User) -> Optional[UserResume]:
    return (
        db.query(UserResume)
        .filter(UserResume.user_id == user.id)
        .order_by(UserResume.is_primary.desc(), UserResume.updated_at.desc())
        .first()
    )
