"""The sample job: scored by the real pipeline, asked once, and never saved."""
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import JobMatch
from app.services import sample_job

REPLY = json.dumps({"requirements": [
    {"requirement": name, "importance": "must", "job_quote": job, "status": "met", "resume_quote": resume} for name, job, resume in (
        ("APIs", "building APIs with FastAPI or Flask", "Python and FastAPI"), ("Search", "such as FAISS", "using FAISS for search"),
        ("Models", "trained models in PyTorch or TensorFlow", "Trained a PyTorch image model"))], "dealbreakers": []})


@pytest.fixture(autouse=True)
def forget_answer():
    sample_job._saved.clear()
    yield
    sample_job._saved.clear()


def test_sample_is_scored_once_and_not_saved():
    client = TestClient(app)
    with patch("app.services.job_verdict.call_llm", return_value=REPLY) as llm:
        results = [client.post("/sample-job").json() for _ in range(3)]
    assert llm.call_count == 1
    assert [(r["decision"], r["score"], r["company"], r["sample"]) for r in results] == [("apply", 5.0, "Kaveri Labs", True)] * 3
    with SessionLocal() as db:
        assert db.query(JobMatch).filter(JobMatch.company == "Kaveri Labs").count() == 0


def test_failed_sample_is_tried_again():
    client = TestClient(app)
    with patch("app.services.job_verdict.call_llm", side_effect=["not json", REPLY]):
        assert [client.post("/sample-job").status_code for _ in range(2)] == [503, 200]


def test_sample_post_has_no_scam_warnings():
    with patch("app.services.job_verdict.call_llm", return_value=REPLY):
        assert sample_job.sample_verdict().scam_flags == []
