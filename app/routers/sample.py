"""The "Try a sample job" button. Nothing is saved."""
from fastapi import APIRouter, HTTPException

from app.services.sample_job import JOB, RESUME, sample_verdict

router = APIRouter(prefix="/sample-job", tags=["sample"])


@router.post("")
def check_sample_job() -> dict:
    verdict = sample_verdict()
    if verdict.decision == "unknown":
        raise HTTPException(503, "The AI is not available right now. Try again in a minute.")
    return {**verdict.model_dump(mode="json"), "sample": True, "sample_resume": RESUME, "sample_post": JOB}
