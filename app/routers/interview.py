"""Interview practice. Nothing here is saved: answers live only in the browser tab."""
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm import LLMError
from app.models import JobMatch, User
from app.ownership import get_current_user, get_owned, get_primary_resume
from app.usage import limit_ai
from app.services.interview import MIN_ANSWER_WORDS, Feedback, Kind, Question, give_feedback, write_questions

router = APIRouter(prefix="/interview", tags=["interview"])


class JobChoice(BaseModel):
    id: str
    name: str


class Target(BaseModel):
    job_id: Optional[str] = None
    role: str = Field("", max_length=120)


class Answer(Target):
    question: str = Field(min_length=1, max_length=600)
    kind: Kind
    answer: str = Field(max_length=6000)


def _job_name(job: JobMatch) -> str:
    return ", ".join(part for part in (job.role_title, job.company) if part) or "Job without a title"


def _context(target: Target, user: User, db: Session) -> tuple[str, str, str]:
    """Returns the role, the job description and the resume."""
    resume = get_primary_resume(db, user)
    resume_text = resume.resume_text if resume else ""
    if target.job_id:
        job = get_owned(db, JobMatch, target.job_id, user, "Job")
        return _job_name(job), job.job_description or "", resume_text
    if not target.role.strip():
        raise HTTPException(400, "Choose a job or type a role first.")
    return target.role.strip(), "", resume_text


def _ask_ai(work: Callable):
    try:
        return work()
    except LLMError as exc:
        raise HTTPException(503, "The AI is not available right now. Try again in a minute.") from exc
    except ValueError as exc:
        raise HTTPException(502, "The AI gave an answer that could not be used. Try again.") from exc


@router.get("/jobs", response_model=list[JobChoice])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Jobs the user has checked, newest first, each once."""
    jobs = (db.query(JobMatch).filter(JobMatch.user_id == user.id, JobMatch.job_description != "")
            .order_by(JobMatch.created_at.desc()).limit(60))
    by_name: dict[str, str] = {}
    for job in jobs:
        by_name.setdefault(_job_name(job), job.id)
    return [JobChoice(id=job_id, name=name) for name, job_id in list(by_name.items())[:30]]


@router.post("/questions", response_model=list[Question], dependencies=[Depends(limit_ai)])
def questions(target: Target, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role, description, resume_text = _context(target, user, db)
    return _ask_ai(lambda: write_questions(role, description, resume_text))


@router.post("/feedback", response_model=Feedback, dependencies=[Depends(limit_ai)])
def feedback(payload: Answer, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if len(payload.answer.split()) < MIN_ANSWER_WORDS:
        raise HTTPException(400, "Answer in at least two full sentences, as you would in the interview.")
    role, _, resume_text = _context(payload, user, db)
    return _ask_ai(lambda: give_feedback(payload.question, payload.kind, payload.answer, role, resume_text))
