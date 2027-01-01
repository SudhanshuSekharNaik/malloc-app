"""
Daily limits, so one visitor cannot use up the site's free AI quota.

Counted per browser, and per network because a browser can clear its cookie.
Networks get more, since a college or office shares one. Only a hash of the
address is stored, and counts from earlier days are deleted.
"""
import hashlib
import ipaddress
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models import AiUsage, User
from app.ownership import get_current_user

NETWORK_SHARE = 3
SITE_SHARE = 10  # the whole site, because a visitor can also change networks
RESETS = "It resets at midnight UTC (5:30 AM in India)."


def _network(request: Request) -> str:
    """The visitor's address, or "" when only the host's own proxy can be seen."""
    # Cloudflare sits in front of Render and always sets this itself. X-Forwarded-For can be made up by the visitor.
    address = request.headers.get("cf-connecting-ip", "") if settings.render else request.client.host if request.client else ""
    try:
        return address if ipaddress.ip_address(address).is_global else ""
    except ValueError:
        return ""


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
    counters = [(f"user:{user.id}", limit, f"You have used today's {limit} free AI requests.")]
    if address := _network(request):
        who = hashlib.sha256(f"{day} {address}".encode()).hexdigest()
        counters.append((f"net:{who}", limit * NETWORK_SHARE, "Your network has used today's free AI requests."))
    counters.append(("site", limit * SITE_SHARE, "This site has used today's free AI requests."))
    request.state.ai_counted = []
    for who, most, message in counters:
        if _add_one(db, day, who) > most:
            raise HTTPException(429, f"{message} {RESETS}")
        request.state.ai_counted.append((day, who))


def give_back(request: Request) -> None:
    """Undoes the count when the request turned out to be invalid, so no AI was used."""
    counted = getattr(request.state, "ai_counted", [])
    if counted:
        with SessionLocal() as db:
            for day, who in counted:
                db.query(AiUsage).filter(AiUsage.day == day, AiUsage.who == who).update({AiUsage.used: AiUsage.used - 1}, synchronize_session=False)
            db.commit()
