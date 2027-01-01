"""
What the agent can do. Each action has typed arguments and returns plain data.

Actions only touch the current user's records. None of them can apply to a job
or send a message: that is always left to the user.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models import JobApplication, JobMatch, Memory, TailoredResumeFile, User, WatchedCompany
from app.ownership import get_primary_resume
from app.services.authenticity_checker import analyze_job_authenticity
from app.services.applying import COMMON_QUESTIONS, answer_form, read_form_questions
from app.services.career_ideas import suggest_titles
from app.services.company_insights import get_company_insights
from app.services.drafting import DraftKind, draft_message
from app.services.job_boards import Board, find_boards, search_openings, starter_boards
from app.services.job_sites import read_linkedin_alert
from app.services.job_verdict import Verdict, judge_job
from app.services.liveness import check_liveness
from app.services.resume_tailor import tailor_resume
from app.services.scraper import looks_like_job

MAX_PREFERENCES = 20
MAX_WATCHED = 40
MAX_SCORED = 5
SHORT_ID = 8
OPEN_STATUSES = ("contacted", "applied", "interview", "no_response")


class ActionError(Exception):
    """A problem the agent should explain to the user."""


@dataclass
class Context:
    db: Session
    user: User
    message: str
    previous_messages: list[str] = field(default_factory=list)
    known_facts: str = ""

    def resume_text(self) -> str:
        resume = get_primary_resume(self.db, self.user)
        if resume is None or not resume.resume_text.strip():
            raise ActionError("No resume is saved. Ask the user to add one in the RESUME tab.")
        return resume.resume_text.strip()

    def owned(self, model, short_id: str, name: str):
        """Finds the user's record from the short ID the model was shown."""
        if not re.fullmatch(r"[0-9a-f-]{8,36}", short_id):
            raise ActionError(f"Unknown {name} ID.")
        record = self.db.query(model).filter(model.user_id == self.user.id, model.id.like(f"{short_id}%")).first()
        if record is None:
            raise ActionError(f"Unknown {name} ID. Use one that was listed.")
        return record

    def job(self, job_id: str) -> tuple[JobMatch, dict]:
        job = self.owned(JobMatch, job_id, "job")
        if not job.job_description:
            raise ActionError("That job is closed or its description could not be read.")
        return job, {"company": job.company or "", "role_title": job.role_title or "", "description": job.job_description}


# --- Checking a job ----------------------------------------------------------

class CheckJob(BaseModel):
    url: Optional[str] = Field(None, description="Job link. Leave out when the user pasted the description instead.")


def _preferences(ctx: Context) -> list[str]:
    return [
        content for (content,) in ctx.db.query(Memory.content)
        .filter(Memory.user_id == ctx.user.id, Memory.status == "active")
        .order_by(Memory.importance.desc(), Memory.updated_at.desc()).limit(MAX_PREFERENCES)
    ]


def _save_check(ctx: Context, url: Optional[str], job_text: str, verdict: Verdict) -> dict:
    job = JobMatch(
        user_id=ctx.user.id, job_url=url, company=verdict.company, role_title=verdict.role_title,
        job_description=job_text, match_score=(verdict.score or 0) * 20, verdict=verdict.decision,
        analysis_json=verdict.model_dump_json(exclude={"liveness": {"description"}}),
    )
    ctx.db.add(job)
    ctx.db.commit()
    return {"job_id": job.id[:SHORT_ID], "job_url": url,
            **verdict.model_dump(mode="json", exclude={"liveness": {"description"}})}


def check_job(ctx: Context, args: CheckJob) -> dict:
    resume_text = ctx.resume_text()
    # An older paste may be another job, so it only counts when no link was given.
    candidates = [ctx.message] if args.url else [ctx.message, *reversed(ctx.previous_messages)]
    pasted = next((m for m in candidates if len(m) > 250 and looks_like_job(m)), "")
    liveness = check_liveness(args.url) if args.url else None
    job_text = (liveness.description if liveness else "") or pasted
    if not job_text and not (liveness and liveness.status == "closed"):
        raise ActionError("No job description could be read. Ask the user to paste the full description here.")

    return _save_check(ctx, args.url, job_text, judge_job(job_text, resume_text, _preferences(ctx), liveness, args.url))


class ScoreJobs(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=MAX_SCORED, description="Job links from find_jobs or the user")


def score_jobs(ctx: Context, args: ScoreJobs) -> dict:
    resume_text, preferences = ctx.resume_text(), _preferences(ctx)

    def judge(url: str) -> tuple[str, Optional[Verdict], str]:  # no database use: this runs in threads
        liveness = check_liveness(url)
        if not liveness.description and liveness.status != "closed":
            return url, None, ""
        return url, judge_job(liveness.description, resume_text, preferences, liveness, url), liveness.description

    with ThreadPoolExecutor(max_workers=2) as pool:  # gentle on free AI limits
        judged = list(pool.map(judge, dict.fromkeys(args.urls)))
    jobs = [_save_check(ctx, url, text, verdict) for url, verdict, text in judged if verdict]
    jobs.sort(key=lambda job: (job["decision"] in ("apply", "maybe"), job["score"] or 0), reverse=True)
    return {"jobs": jobs, "could_not_read": [url for url, verdict, _ in judged if verdict is None]}


class JobId(BaseModel):
    job_id: str = Field(description="ID of a checked job")


def review_scam_risk(ctx: Context, args: JobId) -> dict:
    job, details = ctx.job(args.job_id)
    report = analyze_job_authenticity(details["description"], job.job_url, job.company, job.role_title)
    return {
        "risk_level": report.risk_level, "summary": report.summary,
        "warnings": [c.detail for c in report.layer1_heuristics if c.status != "pass"]
        + [f"{p.pattern}: {p.evidence}" for p in report.layer3_llm_reasoning.matched_patterns],
    }


class CompanyInfo(BaseModel):
    company: str
    website: Optional[str] = Field(None, description="Company website, only if the user or a result gave it")
    job_id: Optional[str] = Field(None, description="Use this job's description as the source")


def research_company(ctx: Context, args: CompanyInfo) -> dict:
    about = ctx.job(args.job_id)[1]["description"] if args.job_id else None
    return get_company_insights(args.company, args.website, about).model_dump()


# --- Finding jobs ------------------------------------------------------------

class FindJobs(BaseModel):
    keywords: list[str] = Field(min_length=1, max_length=12, description='Title words, such as ["AI engineer", "ML intern"]')
    locations: list[str] = Field(default_factory=list, max_length=12,
                                 description='Include city names, such as ["India", "Bengaluru", "Bangalore", "Remote"]')
    exclude: list[str] = Field(default_factory=list, max_length=12,
                               description='Title words to avoid, such as ["sales"]')
    level: Literal["fresher", "any"] = Field("any", description='"fresher" for under 2 years of experience: hides senior roles')


def _watched(ctx: Context) -> list[WatchedCompany]:
    return ctx.db.query(WatchedCompany).filter(WatchedCompany.user_id == ctx.user.id).order_by(WatchedCompany.name).all()


def find_jobs(ctx: Context, args: FindJobs) -> dict:
    watched = [Board(ats=w.ats, board=w.board, name=w.name) for w in _watched(ctx)]
    result = search_openings(watched or starter_boards(), args.keywords, args.locations, args.exclude, level=args.level)
    checked = dict(ctx.db.query(JobMatch.job_url, JobMatch.verdict).filter(JobMatch.user_id == ctx.user.id))
    for opening in result.openings:
        opening.earlier_verdict = checked.get(opening.url, "")
    return {"searched": "the places you chose" if watched else "the starter list",
            **result.model_dump(mode="json")}


class NoArgs(BaseModel):
    pass


def read_job_alert(ctx: Context, args: NoArgs) -> dict:
    jobs = read_linkedin_alert(ctx.message)
    if not jobs:
        raise ActionError("No job links were found in the message. Ask the user to copy the whole LinkedIn alert email, links included.")
    return {"openings": jobs, "matched": len(jobs)}


def suggest_job_titles(ctx: Context, args: NoArgs) -> dict:
    return {"titles": suggest_titles(ctx.resume_text(), ctx.known_facts)}


class Companies(BaseModel):
    companies: list[str] = Field(min_length=1, max_length=10,
                                 description="Company names or job board links. Workday career sites and Internshala also work")


def watch_companies(ctx: Context, args: Companies) -> dict:
    have = {(w.ats, w.board) for w in _watched(ctx)}
    added, unclear, missing = [], {}, []
    for company in args.companies:
        boards = find_boards(company)
        if not boards:
            missing.append(company)
        elif len({b.name.lower() for b in boards}) > 1:
            unclear[company] = [b.name for b in boards]
        else:
            added.append(boards[0].name)
            for board in boards:
                if (board.ats, board.board) not in have and len(have) < MAX_WATCHED:
                    have.add((board.ats, board.board))
                    ctx.db.add(WatchedCompany(user_id=ctx.user.id, **board.model_dump()))
    ctx.db.commit()
    return {"watching": [w.name for w in _watched(ctx)], "added": added, "which_one_did_you_mean": unclear,
            "no_supported_job_board_found": missing}


def stop_watching(ctx: Context, args: Companies) -> dict:
    names = {c.strip().lower() for c in args.companies}
    removed = [w for w in _watched(ctx) if w.name.lower() in names]
    for company in removed:
        ctx.db.delete(company)
    ctx.db.commit()
    return {"removed": [w.name for w in removed], "watching": [w.name for w in _watched(ctx)]}


# --- Applying ----------------------------------------------------------------

def make_resume(ctx: Context, args: JobId) -> dict:
    job, details = ctx.job(args.job_id)
    result = tailor_resume(ctx.resume_text(), details["description"], job.role_title)
    saved = TailoredResumeFile(user_id=ctx.user.id, company=job.company, content_json=result.content.model_dump_json())
    ctx.db.add(saved)
    ctx.db.commit()
    return {"download": f"/tailored-resumes/{saved.id}.pdf", "changes": result.changes, "left_out": result.left_out,
            "rewrites_refused": result.kept_original}


class PrepareApplication(BaseModel):
    job_id: str = Field(description="ID of a checked job")
    questions: list[str] = Field(default_factory=list, max_length=15, description="Form questions the user pasted, if any")


def prepare_application(ctx: Context, args: PrepareApplication) -> dict:
    job, details = ctx.job(args.job_id)
    from_form = args.questions or read_form_questions(job.job_url)
    answers = answer_form(details, from_form or COMMON_QUESTIONS, ctx.resume_text(), ctx.known_facts)
    return {"job_url": job.job_url, "answers": answers,
            "source": "the questions you pasted" if args.questions else "the real form" if from_form else "common questions"}


class Draft(BaseModel):
    job_id: str = Field(description="ID of a checked job")
    kind: DraftKind
    request: str = Field("", max_length=1000, description="The application question, or what the user asked for")


def draft(ctx: Context, args: Draft) -> dict:
    return draft_message(args.kind, ctx.job(args.job_id)[1], ctx.resume_text(), args.request)


Status = Literal["contacted", "applied", "interview", "offer", "rejected", "no_response"]


class SaveApplication(BaseModel):
    job_id: Optional[str] = Field(None, description="ID of a checked job, when there is one")
    company: Optional[str] = None
    role_title: Optional[str] = None
    follow_up_days: int = Field(7, ge=1, le=60)


def _application(app: JobApplication) -> dict:
    return {"application_id": app.id[:SHORT_ID], "company": app.company, "role_title": app.role_title,
            "status": app.status, "applied": app.applied_date.date().isoformat(),
            "follow_up": app.follow_up_date.date().isoformat() if app.follow_up_date else None}


def save_application(ctx: Context, args: SaveApplication) -> dict:
    job = ctx.owned(JobMatch, args.job_id, "job") if args.job_id else None
    company = args.company or (job.company if job else "")
    role = args.role_title or (job.role_title if job else "")
    if not company or not role:
        raise ActionError("The company and role are needed. Ask the user for what is missing.")
    now = datetime.now(timezone.utc)
    app = JobApplication(
        user_id=ctx.user.id, company=company, role_title=role, status="applied", applied_date=now,
        follow_up_date=now + timedelta(days=args.follow_up_days), job_url=job.job_url if job else None,
        match_score=job.match_score if job and job.match_score else None,
    )
    ctx.db.add(app)
    ctx.db.commit()
    return _application(app)


class UpdateApplication(BaseModel):
    application_id: str
    status: Optional[Status] = None
    follow_up_days: Optional[int] = Field(None, ge=1, le=60, description="Move the reminder this many days from today")
    note: Optional[str] = Field(None, max_length=1000)


def update_application(ctx: Context, args: UpdateApplication) -> dict:
    app = ctx.owned(JobApplication, args.application_id, "application")
    if args.status:
        app.status = args.status
    if args.follow_up_days:
        app.follow_up_date = datetime.now(timezone.utc) + timedelta(days=args.follow_up_days)
    if args.note:
        app.notes = f"{app.notes}\n{args.note}" if app.notes else args.note
    ctx.db.commit()
    return _application(app)


class ListApplications(BaseModel):
    only_follow_ups_due: bool = False


def due_applications(ctx: Context):
    return ctx.db.query(JobApplication).filter(
        JobApplication.user_id == ctx.user.id, JobApplication.status.in_(OPEN_STATUSES),
        JobApplication.follow_up_date <= datetime.now(timezone.utc),
    )


def list_applications(ctx: Context, args: ListApplications) -> dict:
    query = due_applications(ctx) if args.only_follow_ups_due else (
        ctx.db.query(JobApplication).filter(JobApplication.user_id == ctx.user.id)
    )
    return {"applications": [_application(a) for a in query.order_by(JobApplication.applied_date.desc()).limit(30)]}


@dataclass(frozen=True)
class Action:
    args: type[BaseModel]
    run: Callable[[Context, BaseModel], dict]
    use: str


ACTIONS: dict[str, Action] = {
    "check_job": Action(CheckJob, check_job,
                        "Judge one job: still open, scam signs, fit with the resume, apply or skip. Returns a job_id."),
    "score_jobs": Action(ScoreJobs, score_jobs, f"Judge up to {MAX_SCORED} job links at once and rank them, best first."),
    "find_jobs": Action(FindJobs, find_jobs, "Search company job boards and career sites, and Internshala, for openings."),
    "read_job_alert": Action(NoArgs, read_job_alert, "Read the jobs in a LinkedIn alert email the user pasted."),
    "suggest_job_titles": Action(NoArgs, suggest_job_titles, "More job titles that fit the resume."),
    "watch_companies": Action(Companies, watch_companies, "Add companies to search. Only when the user asks."),
    "stop_watching": Action(Companies, stop_watching, "Remove companies from the search. Only when the user asks."),
    "research_company": Action(CompanyInfo, research_company, "Facts about a company, with quotes."),
    "review_scam_risk": Action(JobId, review_scam_risk, "A deeper scam review, when a job looks suspicious or the user asks."),
    "make_resume": Action(JobId, make_resume, "Make a tailored resume PDF for a job, without inventing anything."),
    "prepare_application": Action(PrepareApplication, prepare_application,
                                  "Prepare answers for a job's application form, for the user to paste in."),
    "draft_message": Action(Draft, draft, "Draft an email, cover letter, form answer or LinkedIn message."),
    "save_application": Action(SaveApplication, save_application,
                               "Track a job. Only after the user says they applied or asks to save it."),
    "update_application": Action(UpdateApplication, update_application,
                                 "Change an application's status, reminder or notes. Only when the user asks."),
    "list_applications": Action(ListApplications, list_applications, "Show tracked applications or follow-ups due."),
}
