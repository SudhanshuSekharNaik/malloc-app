"""
Memora — Email Outreach & Apply via Email Router.
Endpoints for informal JD parsing, role selection, resume-grounded drafting,
fabrication review, Gmail OAuth2 authentication (gmail.send scope), and user-initiated sending.
"""
import html
import json
import logging
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, UserResume, JobApplication, UserGmailToken
from app.ownership import get_current_user, get_owned, get_primary_resume, is_https
from app.usage import limit_ai
from app.schemas import (
    ParseJDRequest, ParseJDResponse, ParsedJDSchema,
    DraftEmailRequest, DraftEmailResponse,
    GmailAuthStatusResponse, SendEmailRequest, SendEmailResponse
)
from app.services.email_outreach import (
    parse_informal_jd,
    recommend_role_for_resume,
    draft_application_email,
    create_gmail_oauth_url,
    exchange_oauth_code,
    refresh_access_token_if_needed,
    send_gmail_message,
    GMAIL_SEND_SCOPE
)

logger = logging.getLogger("memora.routers.outreach")

router = APIRouter(prefix="/outreach", tags=["outreach"])


# ============================================================================
# Step 1: Parse Informal Job Posting
# ============================================================================

@router.post("/parse-jd", response_model=ParseJDResponse, dependencies=[Depends(limit_ai)])
def parse_job_description(payload: ParseJDRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Step 1: Parses an informal or emoji-bulleted job posting text or URL into structured fields.
    If a resume is available, also evaluates which listed role is the closest match.
    """
    input_text = payload.text or payload.raw_text or payload.job_text or payload.job_description
    input_url = payload.url or payload.job_url
    if not input_text and not input_url:
        raise HTTPException(status_code=400, detail="Please provide either job posting text or a job URL.")

    # 1. Parse informal JD text / URL
    parsed_data = parse_informal_jd(text=input_text, url=input_url)

    # 2. Check if a resume is available to recommend role fit
    if payload.resume_id:
        resume = get_owned(db, UserResume, payload.resume_id, user, "Resume")
    else:
        resume = get_primary_resume(db, user)
    resume_text = resume.resume_text if resume else ""

    # 3. Recommend role if multiple positions exist and resume text is available
    if parsed_data.get("open_positions") and resume_text:
        rec_role, rec_reason = recommend_role_for_resume(parsed_data["open_positions"], resume_text)
        parsed_data["recommended_role"] = rec_role
        parsed_data["recommendation_reason"] = rec_reason

    parsed_schema = ParsedJDSchema(**parsed_data)
    return ParseJDResponse(
        parsed=parsed_schema,
        raw_text_length=len(input_text) if input_text else 0
    )


# ============================================================================
# Step 3: Draft Grounded Application Email
# ============================================================================

@router.post("/draft-email", response_model=DraftEmailResponse, dependencies=[Depends(limit_ai)])
@router.post("/draft", response_model=DraftEmailResponse, dependencies=[Depends(limit_ai)])
def generate_email_draft(payload: DraftEmailRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Step 3: Drafts a concise, humanly written application email grounded strictly in the user's resume.
    Enforces anti-cliché blocklists, evaluates fabrication flags, and computes weak secondary detector signals.
    
    IMPORTANT ARCHITECTURAL REQUIREMENT:
    Drafting an email NEVER sends it. Sending is a completely separate, user-initiated action.
    """
    if not payload.selected_role:
        raise HTTPException(status_code=400, detail="Please select a target role before drafting an email.")

    # 1. Resolve resume text
    resume_text = (payload.resume_text or "").strip()
    if not resume_text:
        if payload.resume_id:
            resume = get_owned(db, UserResume, payload.resume_id, user, "Resume")
        else:
            resume = get_primary_resume(db, user)
        resume_text = resume.resume_text if resume else ""

    if not resume_text:
        raise HTTPException(
            status_code=400,
            detail="Resume content is required to ground the application email. Please upload or select a resume."
        )

    # 2. Draft email
    draft_result = draft_application_email(
        resume_text=resume_text,
        selected_role=payload.selected_role,
        parsed_jd=payload.parsed_jd.model_dump(),
        applicant_name=payload.applicant_name,
        custom_instructions=payload.custom_instructions
    )

    return DraftEmailResponse(**draft_result)


# ============================================================================
# Step 4: Google OAuth2 & Gmail Authentication
# ============================================================================

OAUTH_STATE_COOKIE = "malloc_oauth_state"


def _oauth_page(title: str, message: str, status_code: int = 200, connected_email: Optional[str] = None) -> HTMLResponse:
    """A small popup page. All values are escaped because some come from the URL."""
    notify = ""
    if status_code == 200:
        event = json.dumps({"type": "GMAIL_CONNECTED", "email": connected_email}).replace("<", "\\u003c")
        notify = f"""<script>
            if (window.opener) window.opener.postMessage({event}, window.location.origin);
            setTimeout(() => window.close(), 2000);
        </script>"""
    page = HTMLResponse(status_code=status_code, content=f"""
        <html><body style="font-family:sans-serif;background:#0d1117;color:#fff;padding:40px;text-align:center;">
            <h2>{html.escape(title)}</h2>
            <p>{html.escape(message)}</p>
            <button onclick="window.close()" style="padding:10px 20px;">Close window</button>
            {notify}
        </body></html>""")
    page.delete_cookie(OAUTH_STATE_COOKIE)
    return page


@router.get("/gmail/connect")
def gmail_connect(request: Request, response: Response, user: User = Depends(get_current_user)):
    """
    Starts the Google OAuth2 flow with 'gmail.send' scope only.
    The random state is also kept in a cookie so the callback can prove that
    the same browser started the flow.
    """
    if not settings.gmail_enabled:
        return {"auth_url": None, "configured": False, "scope": GMAIL_SEND_SCOPE,
                "message": "Gmail sending is not set up on this server."}
    redirect = urlparse(settings.google_redirect_uri)
    if redirect.hostname in ("localhost", "127.0.0.1") and redirect.hostname != request.url.hostname:
        # The state cookie would not reach the callback on the other address.
        return {"auth_url": None, "configured": True, "scope": GMAIL_SEND_SCOPE,
                "message": f"To connect Gmail, open the app at {redirect.scheme}://{redirect.netloc}"}
    state = secrets.token_urlsafe(32)
    response.set_cookie(OAUTH_STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", secure=is_https(request))
    return {"auth_url": create_gmail_oauth_url(state), "configured": True, "scope": GMAIL_SEND_SCOPE,
            "message": "Visit auth_url in browser to grant gmail.send access."}


@router.get("/gmail/callback")
def gmail_callback(
    request: Request,
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Checks the state, exchanges the code for tokens and stores them encrypted."""
    if error:
        logger.warning("Google OAuth callback returned an error")
        return _oauth_page("Gmail was not connected", error, 400)

    expected = request.cookies.get(OAUTH_STATE_COOKIE, "")
    if not code or not expected or not secrets.compare_digest(expected.encode(), (state or "").encode()):
        return _oauth_page("Gmail was not connected", "This link has expired. Please connect Gmail again.", 400)
    if not settings.gmail_enabled:
        return _oauth_page("Gmail was not connected", "Gmail sending is not set up on this server.", 400)

    try:
        tokens = exchange_oauth_code(code)
    except Exception as exc:
        logger.error("OAuth token exchange failed: %s", exc)
        return _oauth_page("Gmail was not connected", "Google did not accept the request. Please try again.", 502)

    record = db.query(UserGmailToken).filter(UserGmailToken.user_id == user.id).first()
    if record is None:
        record = UserGmailToken(user_id=user.id)
        db.add(record)
    record.access_token = tokens["access_token"]
    record.refresh_token = tokens.get("refresh_token") or record.refresh_token
    record.expires_at = tokens.get("expires_at")
    record.email = tokens.get("email") or record.email
    record.scopes = tokens.get("scopes", GMAIL_SEND_SCOPE)
    db.commit()
    return _oauth_page("Gmail connected", f"{record.email or 'Your account'} can now send email. Send-only access.",
                       connected_email=record.email)


@router.get("/gmail/status", response_model=GmailAuthStatusResponse)
def get_gmail_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Checks if the user has an active Gmail connection."""
    record = db.query(UserGmailToken).filter(UserGmailToken.user_id == user.id).first()
    if not record or not record.access_token:
        return GmailAuthStatusResponse(
            connected=False,
            configured=settings.gmail_enabled,
            config_note=None if settings.gmail_enabled else "Gmail sending is not set up on this server.",
        )
    return GmailAuthStatusResponse(
        connected=True, email=record.email, scopes=record.scopes, configured=settings.gmail_enabled
    )


@router.post("/gmail/disconnect")
def disconnect_gmail(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Removes the stored Gmail credentials."""
    db.query(UserGmailToken).filter(UserGmailToken.user_id == user.id).delete()
    db.commit()
    return {"success": True, "message": "Gmail access disconnected successfully."}


# ============================================================================
# Step 4: Explicit User Send Action
# ============================================================================

@router.post("/send", response_model=SendEmailResponse)
def send_application_email(payload: SendEmailRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Step 4: Explicitly sends the reviewed application email via the official Gmail API.
    
    NON-NEGOTIABLE SAFETY CONSTRAINTS:
    1. This endpoint is ONLY called when the user explicitly clicks the Send button.
    2. Requires active, authenticated Gmail token (gmail.send scope).
    3. Option to attach resume file and automatically log the application in Job Tracker.
    """
    # 1. Retrieve user's Gmail token
    token_record = db.query(UserGmailToken).filter(UserGmailToken.user_id == user.id).first()
    if not token_record or not token_record.access_token:
        raise HTTPException(
            status_code=401,
            detail="Gmail account is not connected. Please connect your Gmail account before sending."
        )

    # 2. Refresh token if expired
    access_token = refresh_access_token_if_needed(token_record, db)

    # 3. Check for optional resume attachment
    attachment_bytes = None
    attachment_filename = None

    if payload.attach_resume_id:
        resume = get_owned(db, UserResume, payload.attach_resume_id, user, "Resume")
        if resume.resume_text:
            attachment_bytes = resume.resume_text.encode("utf-8")
            # Only the extracted text is stored, so never label it as a PDF.
            attachment_filename = f"{Path(resume.file_name or resume.title or 'Resume').stem}.txt"

    # 4. Send message via Gmail API
    try:
        send_result = send_gmail_message(
            access_token=access_token,
            to_email=payload.to_email,
            subject=payload.subject,
            body_text=payload.body,
            attachment_bytes=attachment_bytes,
            attachment_filename=attachment_filename
        )
    except Exception as exc:
        logger.error("Failed to send email via Gmail API: %s", exc)
        raise HTTPException(status_code=502, detail=f"Failed to send email via Gmail: {str(exc)}")

    # 5. Automatically log to Job Tracker if requested
    job_app_id = None
    if payload.log_to_tracker:
        try:
            now = datetime.now(timezone.utc)
            comp = (payload.company_name or "Direct Employer").strip()
            role = (payload.role_title or "Job Position").strip()

            job_app = JobApplication(
                user_id=user.id,
                company=comp,
                role_title=role,
                status="applied",
                applied_date=now,
                follow_up_date=now + (datetime.now() - datetime.now()), # placeholder handled below
                notes=f"Application email sent directly via Gmail to {payload.to_email} on {now.strftime('%Y-%m-%d %H:%M')}.\nSubject: {payload.subject}",
                tailored_pitch=payload.body[:400]
            )
            from datetime import timedelta
            job_app.follow_up_date = now + timedelta(days=5)
            db.add(job_app)
            db.commit()
            db.refresh(job_app)
            job_app_id = job_app.id
            logger.info("Logged application to Job Tracker (ID: %s) for %s - %s", job_app_id, comp, role)
        except Exception as exc:
            logger.warning("Could not auto-log to Job Tracker: %s", exc)

    return SendEmailResponse(
        success=True,
        message_id=send_result.get("message_id"),
        timestamp=send_result.get("timestamp", datetime.now(timezone.utc).isoformat()),
        recipient=payload.to_email,
        subject=payload.subject,
        job_application_id=job_app_id,
        detail="Application email sent successfully via Gmail API."
    )
