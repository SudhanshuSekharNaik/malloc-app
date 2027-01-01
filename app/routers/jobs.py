"""
Job application tracker (core structure for the reminders/reports
features that build on top of this).

Reminders here mean: a "what's due" query the frontend polls/displays
on load, NOT a background scheduler (APScheduler/Celery). Deliberately
avoiding a scheduler for now - it's real infrastructure complexity for
a single-user MVP, and "show due follow-ups when the app opens" covers
the actual need. Revisit only if this needs to notify you outside of
opening the app (e.g. push notifications).
"""
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, JobApplication
from app.ownership import get_current_user, get_owned
from app.schemas import JobApplicationCreate, JobApplicationUpdate, JobApplicationOut

logger = logging.getLogger("memora.jobs")
router = APIRouter(prefix="/jobs", tags=["jobs"])


def _format_name(val: str) -> str:
    val = val.strip()
    if not val:
        return val
    # If all lowercase, title-case it (e.g. accenture -> Accenture, google -> Google)
    if val.islower():
        return val.title()
    return val


@router.post("", response_model=JobApplicationOut)
@router.post("/", response_model=JobApplicationOut)
def create_job(
    payload: JobApplicationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> JobApplication:
    applied_date = payload.applied_date or datetime.now(timezone.utc)
    follow_up_date = applied_date + timedelta(days=payload.follow_up_days or 7)

    company = _format_name(payload.company)
    role_title = _format_name(payload.role_title)

    job = JobApplication(
        user_id=user.id,
        company=company,
        role_title=role_title,
        status=payload.status,
        job_url=payload.job_url,
        notes=payload.notes,
        match_score=payload.match_score,
        tailored_pitch=payload.tailored_pitch,
        applied_date=applied_date,
        follow_up_date=follow_up_date,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[JobApplicationOut])
@router.get("/", response_model=list[JobApplicationOut])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[JobApplication]:
    return (
        db.query(JobApplication)
        .filter(JobApplication.user_id == user.id)
        .order_by(JobApplication.applied_date.desc())
        .all()
    )


@router.get("/due-followups", response_model=list[JobApplicationOut])
def due_followups(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[JobApplication]:
    """
    Applications whose follow_up_date has passed and are still in an
    open (non-terminal) status. This is what the frontend should poll
    on load to show a reminder banner.
    """
    now = datetime.now(timezone.utc)
    terminal_statuses = ("offer", "rejected")

    return (
        db.query(JobApplication)
        .filter(
            JobApplication.user_id == user.id,
            JobApplication.follow_up_date <= now,
            JobApplication.status.notin_(terminal_statuses),
        )
        .order_by(JobApplication.follow_up_date.asc())
        .all()
    )


@router.patch("/{job_id}", response_model=JobApplicationOut)
def update_job(
    job_id: str, payload: JobApplicationUpdate, user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobApplication:
    job = get_owned(db, JobApplication, job_id, user, "Job application")

    updates = payload.model_dump(exclude_unset=True)
    if "company" in updates and updates["company"]:
        updates["company"] = _format_name(updates["company"])
    if "role_title" in updates and updates["role_title"]:
        updates["role_title"] = _format_name(updates["role_title"])

    for field, value in updates.items():
        setattr(job, field, value)

    db.commit()
    db.refresh(job)
    return job


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    job = get_owned(db, JobApplication, job_id, user, "Job application")
    db.delete(job)
    db.commit()
