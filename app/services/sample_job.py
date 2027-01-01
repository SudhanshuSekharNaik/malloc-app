"""A made-up resume and job, scored by the real pipeline, so visitors can try the app without a resume."""
import threading

from app.services.job_verdict import Verdict, judge_job

RESUME = """Asha Verma
B.Tech in Information Technology, 2026
Skills: Python, FastAPI, PyTorch, FAISS, Docker, SQL
AI Engineer Intern, May to August 2026
- Built a retrieval service in Python and FastAPI over 5,000 support documents, using FAISS for search.
- Trained a PyTorch image model that reached 90% accuracy on a held-out test set.
Projects
- Food detection app: found dishes in phone photos and returned their calories through an API."""

JOB = """AI Engineer, Kaveri Labs
Location: Bengaluru or remote within India
We are hiring graduates from the 2025 and 2026 batches.
You will build search and question answering over company documents.
Requirements:
- Strong Python, and experience building APIs with FastAPI or Flask
- Hands-on work with retrieval or vector search, such as FAISS
- You have trained models in PyTorch or TensorFlow
- You can package services with Docker
Nice to have:
- Experience running services on Kubernetes
- Experience evaluating language model output"""

PREFERENCES = ["Wants AI Engineer or ML Engineer roles", "Wants to work in Bengaluru or remotely", "Graduated in 2026, so looking for fresher roles"]

_lock = threading.Lock()
_saved: list[Verdict] = []


def sample_verdict() -> Verdict:
    """Asks the AI once, then reuses the answer, so visitors can't use up the daily AI limit."""
    with _lock:
        if not _saved:
            verdict = judge_job(JOB, RESUME, PREFERENCES)
            verdict.company, verdict.role_title = "Kaveri Labs", "AI Engineer"
            if verdict.decision == "unknown":
                return verdict
            _saved.append(verdict)
        return _saved[0]
