"""The accuracy test: collecting jobs, labelling them, judging them and the report."""
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import accuracy
from app.services.job_boards import Opening, SearchResult
from app.services.job_verdict import Verdict
from app.services.liveness import Liveness

JOBS = [{"id": str(i), "url": f"https://x.com/{i}", "company": "Acme", "title": f"Job {i}", "location": "Pune", "description": "Python",
         "liveness": {"status": "active", "evidence": "Listed", "source": "x"}} for i in range(1, 5)]


def said(decision, score=3.0):
    return Verdict(decision=decision, headline="Because.", score=score).model_dump(mode="json")


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "jobs.json").write_text(json.dumps(JOBS))
    (tmp_path / "resume.txt").write_text("My resume")
    return tmp_path


def test_collect_keeps_readable_open_jobs_once(tmp_path):
    openings = [Opening(company="A", title=t, url=f"https://x.com/{u}") for t, u in
                [("Good", 1), ("Good", 2), ("Closed", 3), ("Short", 4), ("Other", 5)]]
    pages = {"3": ("closed", "x" * 900), "4": ("active", "short")}

    def read(url):
        status, text = pages.get(url[-1], ("active", "x" * 900))
        return Liveness(status=status, evidence="", source="", description=text)

    resume = tmp_path / "cv.txt"
    resume.write_text("resume " * 100)
    found = SearchResult(openings=openings, matched=5, companies_read=1, companies_failed=[])
    with patch.object(accuracy, "search_openings", return_value=found), patch.object(accuracy, "check_liveness", side_effect=read):
        accuracy.collect(tmp_path / "e", resume)
        with pytest.raises(SystemExit, match="already collected"):
            accuracy.collect(tmp_path / "e", resume)
    saved = json.loads((tmp_path / "e" / "jobs.json").read_text("utf-8"))
    assert sorted(j["title"] for j in saved) == ["Good", "Other"]


def test_an_unreadable_resume_is_refused(tmp_path):
    (tmp_path / "cv.docx").write_bytes(b"PK" * 400)
    with pytest.raises(SystemExit, match="PDF"):
        accuracy.collect(tmp_path / "e", tmp_path / "cv.docx")


def test_labels_are_saved_at_once_and_can_change(folder):
    client = TestClient(accuracy.label_app(folder))
    assert "Label jobs" in client.get("/").text
    assert len(client.get("/jobs").json()["jobs"]) == 4
    for choice in ("apply", "skip"):
        assert client.post("/labels", json={"id": "1", "label": choice}).status_code == 200
    assert client.post("/labels", json={"id": "99", "label": "skip"}).status_code == 404
    assert client.post("/labels", json={"id": "2", "label": "great"}).status_code == 422
    assert client.get("/jobs").json()["labels"] == {"1": "skip"}


def test_jobs_collected_before_the_cleaning_was_added_are_cleaned_too(folder):
    old = {**JOBS[0], "url": "https://internshala.com/job/detail/x1", "description": "Login\nAbout the job\nPython\nApply now\nOther jobs"}
    (folder / "jobs.json").write_text(json.dumps([old]))
    assert accuracy._jobs(folder)[0]["description"] == "About the job\nPython"


def test_only_labelled_jobs_are_judged_and_a_stopped_run_continues(folder, monkeypatch):
    monkeypatch.setattr(accuracy.time, "sleep", lambda seconds: None)
    (folder / "labels.json").write_text(json.dumps({"1": "apply", "2": "skip"}))
    good, busy = Verdict(decision="apply", headline="x", score=4.5), Verdict(decision="unknown", headline="The AI could not score this job. Please try again.")
    with patch.object(accuracy, "judge_job", side_effect=[busy] * 6), pytest.raises(SystemExit, match="later"):
        accuracy.run(folder)
    with patch.object(accuracy, "judge_job", side_effect=[good, busy, busy, busy]):
        accuracy.run(folder)  # one job the AI cannot answer does not stop the others
    assert list(json.loads((folder / "results.json").read_text())) == ["1"]
    with patch.object(accuracy, "judge_job", side_effect=[busy, good]) as judge:
        accuracy.run(folder)
    assert judge.call_args.args[:2] == ("Python", "My resume")
    assert list(json.loads((folder / "results.json").read_text())) == ["1", "2"]


def test_the_report_counts_agreement_and_shows_the_worst_mistakes_first():
    labels = {"1": "apply", "2": "maybe", "3": "skip", "4": "skip"}
    text = accuracy.compare(JOBS, labels, {"1": said("apply"), "2": said("skip"), "3": said("apply"), "4": said("unknown", None)})
    assert "**1 of 4 jobs (25%).**" in text
    assert "It said apply 2 times. I had labelled 1 of those skip." in text
    assert 'answering "skip" would score 50%' in text
    assert "| skip | 1 | 0 | 0 | 1 |" in text
    assert text.index("Job 3, Acme") < text.index("Job 2, Acme") and "Job 1, Acme" not in text


def test_the_likely_range_matches_known_values():
    low, high = accuracy.likely_range(30, 40)
    assert (round(low, 3), round(high, 3)) == (0.598, 0.858)


def test_nothing_to_compare():
    assert accuracy.compare(JOBS, {"1": "apply"}, {}) is None
