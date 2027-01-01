"""Internshala job pages: only the job itself may reach the AI, and the last day to apply is read."""
from datetime import date, timedelta

import httpx
import pytest

from app.services.liveness import check_liveness
from app.services.scraper import only_the_job

URL = "https://internshala.com/job/detail/ai-engineer-job-at-acme1"


def page(apply_by):
    return f"""<html><head><title>AI Engineer Fresher Job at Acme</title></head><body>
<div>Login with Google</div><div>Register - As a Student</div><div>AI Engineer</div><div>Start Date</div><div>Immediately</div>
<div>Experience</div><div>No experience required</div><div>No experience required</div><div>Apply By</div><div>{apply_by}</div>
<div>Share on WhatsApp</div><div>Copy link</div><div>Continue with Google</div>
<h2>About the job</h2><p>You will build retrieval services. Responsibilities: write Python. Qualifications: a degree.</p>
<h3>Skill(s) required</h3><p>Python</p><p>Earn certifications in these skills</p><p>Learn Python</p>
<h3>Other requirements</h3><p>Freshers can apply.</p><div>Activity on Internshala</div><div>Apply now</div>
<div>Similar jobs you can apply to</div><div>Java Trainer</div><div>5 year(s)</div></body></html>"""


@pytest.fixture
def check(monkeypatch):
    monkeypatch.setattr("app.services.safe_fetch.socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 443))])

    def run(days):
        text = (date.today() + timedelta(days=days)).strftime("%d %b' %y")
        with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, html=page(text)))) as client:
            return check_liveness(URL, client)
    return run


def test_only_the_job_is_kept(check):
    text = check(10).description
    assert text.startswith("Start Date") and text.endswith("Freshers can apply.")
    assert text.count("No experience required") == 1
    for junk in ("Login", "Share on", "Copy link", "Continue with", "Earn cert", "Learn Python", "Java Trainer", "5 year"):
        assert junk not in text


def test_the_last_day_to_apply_decides_whether_it_is_open(check):
    assert check(10).status == "active"
    assert check(-3).status == "closed"


def test_cleaning_twice_or_another_site_changes_nothing(check):
    text = check(10).description
    assert only_the_job(URL, text) == text
    other = "Menu\nAbout the job\nPython\nApply now\nFooter"
    assert only_the_job("https://example.com/job", other) == other
