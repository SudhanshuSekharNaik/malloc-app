import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.database import Base, engine
from app.ownership import ensure_session
from app.routers import chat, media, memories, jobs, matcher, ats, outreach, resume_pdf, session, interview, sample, reach
from app.usage import give_back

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
app.include_router(outreach.router)
app.include_router(outreach.router, prefix="/api")
app.include_router(resume_pdf.router)
app.include_router(interview.router)
app.include_router(sample.router)
app.include_router(reach.router)
app.include_router(session.router)
app.include_router(session.router, prefix="/api")

MAX_REQUEST_BYTES = 10 * 1024 * 1024


@app.middleware("http")
async def refuse_large_requests(request: Request, call_next):
    size = request.headers.get("content-length", "")
    if "chunked" in request.headers.get("transfer-encoding", "").lower():
        return JSONResponse(status_code=411, content={"detail": "Send the size of the request."})
    if size.isdigit() and int(size) > MAX_REQUEST_BYTES:
        return JSONResponse(status_code=413, content={"detail": "This file is too large. The limit is 10 MB."})
    return await call_next(request)


NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}


@app.get("/", include_in_schema=False)
def landing() -> FileResponse:
    return FileResponse(STATIC_DIR / "landing.html", headers=NO_CACHE)


@app.get("/app", include_in_schema=False)
def web_app(request: Request) -> FileResponse:
    response = FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE)
    ensure_session(request, response)  # before the page starts parallel API calls
    return response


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
        "local_models": settings.local_models,
        "memora_model": settings.memora_model,
    }


@app.get("/health")
def health():
    return {"status": "ok", "stage": 1}


@app.exception_handler(RequestValidationError)
async def invalid_request_handler(request, exc):
    give_back(request)
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    logging.getLogger("memora.main").exception("Unhandled exception")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
