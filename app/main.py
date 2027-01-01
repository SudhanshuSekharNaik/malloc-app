import logging
from pathlib import Path

from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.database import Base, engine
from app.ownership import ensure_session, get_current_user
from app.routers import chat, media, memories, jobs, matcher, ats, authenticity, insights, outreach, session, verdict

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="malloc()",
    description="Voice-enabled personal AI assistant with long-term memory backend API and web interface",
    version="0.1.0-stage1",
)

# Mount static files directory
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Stage 1: create tables directly. Alembic migrations arrive once the
# schema stabilizes (Stage 4+, alongside the memory tables).
Base.metadata.create_all(bind=engine)


def remove_unencrypted_gmail_tokens() -> None:
    """Deletes tokens saved before encryption. They can no longer be used, only leaked."""
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM user_gmail_tokens WHERE access_token NOT LIKE 'gAAAA%'"))


remove_unencrypted_gmail_tokens()

app.include_router(chat.router)
app.include_router(chat.router, prefix="/api")
app.include_router(media.router)
app.include_router(media.router, prefix="/api")
app.include_router(memories.router)
app.include_router(memories.router, prefix="/api")
app.include_router(jobs.router)
app.include_router(jobs.router, prefix="/api")
app.include_router(matcher.router)
app.include_router(matcher.router, prefix="/api")
app.include_router(ats.router)
app.include_router(ats.router, prefix="/api")
app.include_router(authenticity.router)
app.include_router(authenticity.router, prefix="/api")
app.include_router(insights.router)
app.include_router(insights.router, prefix="/api")
app.include_router(outreach.router)
app.include_router(outreach.router, prefix="/api")
app.include_router(session.router)
app.include_router(session.router, prefix="/api")
app.include_router(verdict.router)
app.include_router(verdict.router, prefix="/api")

# Aliases for authenticity checker
@app.post("/api/jobs/authenticity-check", response_model=authenticity.AuthenticityReport, tags=["authenticity"])
@app.post("/api/authenticity/check", response_model=authenticity.AuthenticityReport, tags=["authenticity"])
def api_authenticity_check(payload: authenticity.AuthenticityCheckRequest):
    return authenticity.check_authenticity(payload)

# Alias for /api/resume/suggest-edits
@app.post("/api/resume/suggest-edits", response_model=matcher.SuggestEditsOut, tags=["matcher"])
def api_suggest_edits(
    payload: matcher.SuggestEditsRequest, user=Depends(get_current_user), db=Depends(matcher.get_db)
):
    return matcher.suggest_resume_edits(payload, user, db)

# Aliases for company insights
@app.post("/api/company/insights", response_model=insights.CompanyInsightsOut, tags=["insights"])
@app.post("/api/insights/company", response_model=insights.CompanyInsightsOut, tags=["insights"])
def api_company_insights(payload: insights.CompanyInsightsRequest, db=Depends(insights.get_db)):
    return insights.analyze_company(payload, db)




@app.get("/")
def root(request: Request):
    """Serves the rich web UI for browsers, or API status for JSON clients."""
    index_file = STATIC_DIR / "index.html"
    no_cache_headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0"
    }
    if index_file.exists():
        response = FileResponse(index_file, headers=no_cache_headers)
        ensure_session(request, response)  # before the page starts parallel API calls
        return response
    return {
        "name": "malloc() API",
        "status": "online",
        "version": "0.1.0-stage1",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/api")
def api_info():
    """Explicit JSON API info endpoint."""
    return {
        "name": "malloc() API",
        "status": "online",
        "version": "0.1.0-stage1",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/api/settings")
def get_settings():
    """Read-only. Keys are set through environment variables, never over HTTP."""
    return {
        "llm_provider": settings.llm_provider,
        "groq_api_key_configured": bool(settings.groq_api_key and settings.groq_api_key.strip()),
        "anthropic_api_key_configured": bool(settings.anthropic_api_key and settings.anthropic_api_key.strip()),
        "groq_model": settings.groq_model,
        "memora_model": settings.memora_model,
    }


@app.get("/health")
def health():
    return {"status": "ok", "stage": 1}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    logging.getLogger("memora.main").exception("Unhandled exception")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
