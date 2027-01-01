"""
Resume Parser Service.

Extracts structured and plain text from PDF and TXT resume files.
"""
import io
import logging
import re
from pypdf import PdfReader

logger = logging.getLogger("memora.resume_parser")


class ResumeParseError(RuntimeError):
    """Raised when parsing resume file fails."""


def parse_pdf_resume(file_bytes: bytes) -> str:
    """
    Extracts text from PDF bytes using pypdf.
    """
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        pages_text = []
        links: list[str] = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text:
                pages_text.append(text.strip())
            links += [str(a.get_object().get("/A", {}).get("/URI", "")) for a in page.get("/Annots") or []]
        full_text = "\n\n".join(pages_text).strip()
        if not full_text:
            raise ResumeParseError("No readable text found in PDF. It may be a scanned image.")
        # Resumes often show only "LinkedIn" or "GitHub": keep the address behind the word.
        links = [link for link in dict.fromkeys(links) if link.startswith("http") and link not in full_text]
        return f"{full_text}\n\nLinks: {', '.join(links)}" if links else full_text
    except Exception as exc:
        logger.exception("PDF parsing error")
        raise ResumeParseError(f"Failed to parse PDF resume: {exc}") from exc


def extract_resume_text(file_bytes: bytes, filename: str) -> str:
    """
    Dispatcher to extract text based on filename extension.
    """
    filename_lower = filename.lower()
    if filename_lower.endswith(".pdf"):
        return parse_pdf_resume(file_bytes)
    elif filename_lower.endswith((".txt", ".md", ".rtf")):
        try:
            return file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return file_bytes.decode("latin-1", errors="ignore")
    else:
        # Try UTF-8 first, fallback to PDF parser
        try:
            return file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return parse_pdf_resume(file_bytes)


BULLET = re.compile(r"^(?:[•*\-–—◦▪●]|\d+[.)]\s)\s*")


def join_wrapped_bullets(text: str) -> str:
    """PDF text breaks long bullets over several lines. This puts each bullet back on one line."""
    joined: list[str] = []
    open_bullet = False
    for line in (raw.strip() for raw in text.splitlines()):
        if BULLET.match(line):
            joined.append(line)
            open_bullet = True
        elif open_bullet and line and not line.isupper() and "|" not in line and len(joined[-1]) >= 60:
            joined[-1] += f" {line}"
        else:
            joined.append(line)
            open_bullet = False
        if joined[-1].endswith((".", "!", ":")):
            open_bullet = False
    return "\n".join(joined)
