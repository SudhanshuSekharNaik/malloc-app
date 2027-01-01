"""
Reach out: find a company's published contacts, draft a message, send it once.

One company at a time, and only when the user presses Send. The limits below keep
this from turning into bulk email.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Callable, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import LLMError
from app.models import JobApplication, OutreachMessage, TailoredResumeFile, User, UserGmailToken
from app.ownership import get_current_user, get_owned, get_primary_resume
from app.usage import limit_ai
from app.services.cold_outreach import analyse, write_first_message, write_follow_up
from app.services.company_site import EMAIL, Site, SiteError, accepts_mail, read_recent_site
from app.services.email_outreach import refresh_access_token_if_needed, send_gmail_message
from app.services.job_boards import find_boards, search_openings
from app.services.resume_pdf import render_resume
from app.services.resume_tailor import TailoredContent

logger = logging.getLogger("memora.reach")
router = APIRouter(prefix="/reach", tags=["reach out"])

MAX_A_DAY = 10
FOLLOW_UP_AFTER = timedelta(days=7)  # five working days


class Find(BaseModel):
    website: str = Field(min_length=3, max_length=300)


class Draft(Find):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=2, max_length=120)
    kind: Literal["email", "linkedin"] = "email"
    person: Optional[str] = Field(None, max_length=80)


class Message(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=20, max_length=5000)
    resume_id: Optional[str] = None
    sent_by: Literal["gmail", "me"]

    @field_validator("to")
    @classmethod
    def one_address(cls, value: str) -> str:
        if not EMAIL.fullmatch(value.strip()):
            raise ValueError("Enter one email address")
        return value.strip()

    @field_validator("subject")
    @classmethod
    def one_line(cls, value: str) -> str:
        return " ".join(value.split())


class FirstMessage(Message):
    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=2, max_length=120)
    domain: str = Field(max_length=253)
    again: bool = False


def _ask_ai(work: Callable):
    try:
        return work()
    except LLMError as exc:
        raise HTTPException(503, "The AI is not available right now. Try again in a minute.") from exc
    except ValueError as exc:
        raise HTTPException(502, "The AI gave an answer that could not be used. Try again.") from exc


def _read(website: str) -> Site:
    try:
        return read_recent_site(website)
    except SiteError as exc:
        raise HTTPException(422, str(exc)) from exc


def _simple(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _earlier_contact(db: Session, user: User, company: str, domain: str) -> Optional[str]:
    sent = (db.query(OutreachMessage).filter(OutreachMessage.user_id == user.id, OutreachMessage.domain == domain)
            .order_by(OutreachMessage.sent_at.desc()).first())
    if sent:
        return f"You wrote to {sent.to_email} on {sent.sent_at:%d %b %Y}."
    for job in db.query(JobApplication).filter(JobApplication.user_id == user.id):
        if _simple(job.company) == _simple(company):
            return f"{job.role_title} at this company is already in your applications, from {job.applied_date:%d %b %Y}."
    return None


def _openings(site: Site) -> dict:
    boards = find_boards(site.job_board) if site.job_board else []
    found = search_openings(boards[:1], [], [], []) if boards else None
    if not found or found.companies_failed:
        return {"count": None, "jobs": []}
    return {"count": found.matched, "jobs": [o.model_dump(mode="json", include={"title", "location", "url"}) for o in found.openings[:5]]}


@router.post("/find", dependencies=[Depends(limit_ai)])
def find(payload: Find, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    site = _read(payload.website)
    resume = get_primary_resume(db, user)
    company = _ask_ai(lambda: analyse(site, resume.resume_text if resume else ""))
    mail = {domain: accepts_mail(domain) for domain in {e.address.split("@")[1].lower() for e in site.emails}}
    return {
        **company.model_dump(), "domain": site.domain, "website": site.url, "careers_page": site.careers_page,
        "emails": [{**e.model_dump(), "accepts_mail": mail[e.address.split("@")[1].lower()]} for e in site.emails],
        "openings": _openings(site), "pages_read": [p.url for p in site.pages],
        "earlier_contact": _earlier_contact(db, user, company.name, site.domain),
    }


@router.post("/draft", dependencies=[Depends(limit_ai)])
def draft(payload: Draft, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    resume = get_primary_resume(db, user)
    if not resume:
        raise HTTPException(400, "Add your resume first. The message is written from it.")
    site = _read(payload.website)
    return _ask_ai(lambda: write_first_message(site, payload.company, resume.resume_text, payload.role, payload.kind, payload.person))


@router.get("/resumes")
def resume_pdfs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Resume PDFs the agent made, which can be attached."""
    files = db.query(TailoredResumeFile).filter(TailoredResumeFile.user_id == user.id).order_by(TailoredResumeFile.created_at.desc()).limit(10)
    return [{"id": f.id, "name": f"Made for {f.company or 'a job'}, {f.created_at:%d %b}"} for f in files]


def _check_daily_limit(db: Session, user: User) -> None:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    sent = db.query(func.count(OutreachMessage.id)).filter(OutreachMessage.user_id == user.id, OutreachMessage.sent_at >= since).scalar()
    if sent >= MAX_A_DAY:
        raise HTTPException(429, f"That is {MAX_A_DAY} messages in a day, which is the limit. A few well-chosen ones get more replies.")


def _send(db: Session, user: User, message: Message) -> None:
    """Sends through the user's Gmail, unless they already sent it themselves."""
    if message.sent_by == "me":
        return
    token = db.query(UserGmailToken).filter(UserGmailToken.user_id == user.id).first()
    if not token or not token.access_token:
        raise HTTPException(401, "Connect Gmail first, or copy the message and send it yourself.")
    attachment = name = None
    if message.resume_id:
        content = TailoredContent.model_validate_json(get_owned(db, TailoredResumeFile, message.resume_id, user, "Resume").content_json)
        attachment, name = render_resume(content), re.sub(r"[^A-Za-z0-9]+", "_", f"{content.name} Resume").strip("_") + ".pdf"
    try:
        send_gmail_message(access_token=refresh_access_token_if_needed(token, db), to_email=message.to, subject=message.subject,
                           body_text=message.text, attachment_bytes=attachment, attachment_filename=name)
    except Exception as exc:
        logger.error("Gmail did not send the message: %s", exc)
        raise HTTPException(502, "Gmail did not send the message. Connect Gmail again and retry.") from exc


@router.post("/send")
def send(payload: FirstMessage, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    earlier = _earlier_contact(db, user, payload.company, payload.domain)
    if earlier and not payload.again:
        raise HTTPException(409, earlier)
    _check_daily_limit(db, user)
    _send(db, user, payload)

    now = datetime.now(timezone.utc)
    job = JobApplication(user_id=user.id, company=payload.company, role_title=payload.role, status="contacted", job_url=f"https://{payload.domain}",
                         notes=f"Wrote to {payload.to}", applied_date=now, last_contact_date=now, follow_up_date=now + FOLLOW_UP_AFTER,
                         tailored_pitch=payload.text)
    db.add(job)
    db.flush()
    db.add(OutreachMessage(user_id=user.id, application_id=job.id, domain=payload.domain, to_email=payload.to,
                           subject=payload.subject, body=payload.text, sent_at=now))
    db.commit()
    return {"application_id": job.id, "follow_up": job.follow_up_date.date().isoformat()}


def _first_message(application_id: str, user: User, db: Session) -> tuple[JobApplication, OutreachMessage]:
    job = get_owned(db, JobApplication, application_id, user, "Application")
    messages = (db.query(OutreachMessage).filter(OutreachMessage.user_id == user.id, OutreachMessage.application_id == job.id)
                .order_by(OutreachMessage.sent_at).all())
    if not messages:
        raise HTTPException(404, "No message to follow up on was found.")
    if len(messages) > 1:
        raise HTTPException(409, "You already followed up once. Leave it there: a third message rarely helps.")
    return job, messages[0]


@router.post("/follow-up/{application_id}/draft", dependencies=[Depends(limit_ai)])
def draft_follow_up(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    job, first = _first_message(application_id, user, db)
    resume = get_primary_resume(db, user)
    written = _ask_ai(lambda: write_follow_up(first.subject, first.body, resume.resume_text if resume else ""))
    return {**written, "to": first.to_email, "company": job.company}


@router.post("/follow-up/{application_id}/send")
def send_follow_up(application_id: str, payload: Message, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    job, first = _first_message(application_id, user, db)
    _check_daily_limit(db, user)
    _send(db, user, payload)
    now = datetime.now(timezone.utc)
    db.add(OutreachMessage(user_id=user.id, application_id=job.id, domain=first.domain, to_email=payload.to,
                           subject=payload.subject, body=payload.text, sent_at=now))
    job.last_contact_date, job.follow_up_date = now, None
    job.notes = f"{job.notes or ''}\nFollowed up on {now:%d %b %Y}".strip()
    db.commit()
    return {"application_id": job.id, "follow_up": None}
