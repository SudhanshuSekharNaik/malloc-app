"""Downloads a resume the agent tailored."""
import re

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import TailoredResumeFile, User
from app.ownership import get_current_user, get_owned
from app.services.resume_pdf import render_resume
from app.services.resume_tailor import TailoredContent

router = APIRouter(prefix="/tailored-resumes", tags=["resume"])


@router.get("/{resume_id}.pdf")
def download(resume_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    saved = get_owned(db, TailoredResumeFile, resume_id, user, "Resume")
    content = TailoredContent.model_validate_json(saved.content_json)
    name = re.sub(r"[^A-Za-z0-9]+", "_", f"{content.name} {saved.company or ''} Resume").strip("_")
    return Response(render_resume(content), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
