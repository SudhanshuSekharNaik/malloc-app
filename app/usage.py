"""
Daily limits, so one visitor cannot use up the site's free AI quota.

Counted per browser, and per network because a browser can clear its cookie.
Networks get more, since a college or office shares one. Only a hash of the
address is stored, and counts from earlier days are deleted.
"""
import hashlib
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AiUsage, User
from app.ownership import get_current_user

NETWORK_SHARE = 3


def _add_one(db: Session, day: str, who: str) -> int:
    """Counts one use and returns today's total. The database adds, so parallel requests are all counted."""
    row = db.query(AiUsage).filter(AiUsage.day == day, AiUsage.who == who)
    if not row.update({AiUsage.used: AiUsage.used + 1}, synchronize_session=False):
        try:
            db.query(AiUsage).filter(AiUsage.day < day).delete(synchronize_session=False)
            db.add(AiUsage(day=day, who=who, used=1))
            db.flush()
        except IntegrityError:  # a parallel request created it first
            db.rollback()
            row.update({AiUsage.used: AiUsage.used + 1}, synchronize_session=False)
    used = row.with_entities(AiUsage.used).scalar()
    db.commit()
    return used


def limit_ai(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Add to every endpoint that asks the AI something."""
    limit = settings.ai_requests_per_day
    if not limit:
        return
    day = datetime.now(timezone.utc).date().isoformat()
    address = request.client.host if request.client else ""
    network = hashlib.sha256(f"{day} {address}".encode()).hexdigest()
    if _add_one(db, day, f"user:{user.id}") > limit or _add_one(db, day, f"net:{network}") > limit * NETWORK_SHARE:
        raise HTTPException(429, f"You have used today's {limit} free AI requests. They reset at midnight UTC (5:30 AM in India).")
