"""Apply-or-skip verdict for a single job posting."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Memory, User
from app.ownership import get_current_user, get_primary_resume
from app.services.job_verdict import Verdict, judge_job
from app.services.liveness import check_liveness

router = APIRouter(prefix="/verdict", tags=["verdict"])

MAX_PREFERENCES = 20


class VerdictRequest(BaseModel):
    job_url: Optional[str] = Field(default=None, max_length=2000)
    job_text: Optional[str] = Field(default=None, max_length=50000)
    resume_text: Optional[str] = Field(default=None, max_length=50000)


@router.post("", response_model=Verdict)
def get_verdict(
    payload: VerdictRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Verdict:
    url = (payload.job_url or "").strip()
    job_text = (payload.job_text or "").strip()
    if not url and not job_text:
        raise HTTPException(status_code=400, detail="Paste a job link or the job description.")

    resume_text = (payload.resume_text or "").strip()
    if not resume_text:
        resume = get_primary_resume(db, user)
        resume_text = resume.resume_text.strip() if resume else ""
    if not resume_text:
        raise HTTPException(status_code=400, detail="Add your resume in RESUME_MATCHER first.")

    preferences = [
        m.content
        for m in db.query(Memory)
        .filter(Memory.user_id == user.id, Memory.status == "active")
        .order_by(Memory.importance.desc(), Memory.updated_at.desc())
        .limit(MAX_PREFERENCES)
    ]

    liveness = check_liveness(url) if url else None
    job_text = job_text or (liveness.description if liveness else "")
    if not job_text and not (liveness and liveness.status == "closed"):
        raise HTTPException(
            status_code=422,
            detail="We could not read the job from that link. Paste the job description too.",
        )
    return judge_job(job_text, resume_text, preferences, liveness, url or None)
