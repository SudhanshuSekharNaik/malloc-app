"""Mistakes found by comparing malloc() with hand-labelled jobs on 1 January 2027."""
import json
from unittest.mock import patch

import httpx
import pytest

from app import accuracy
from app.services.board_registry import Board
from app.services.job_boards import _read_opening
from app.services.job_verdict import judge_job, years_asked
from app.services.liveness import check_liveness

RESUME = "B.Tech in Information Technology, 2026. Python, FastAPI, Docker. AI intern for 5 months."
SKILLS = ["Python", "FastAPI", "Docker"]


def judge(rule, reason="You do not meet this.", extra=(), skills=SKILLS):
    job = f"Needs {', '.join(skills)}. {rule} " + " ".join(e[1] for e in extra)
    item = lambda name, quote, status: {"requirement": name, "importance": "must", "job_quote": quote, "status": status,
                                        "resume_quote": name if status != "missing" else None}
    reply = {"requirements": [*(item(s, s, "met") for s in skills), *(item(n, q, "missing") for n, q in extra)],
             "dealbreakers": [{"reason": reason, "job_quote": rule}]}
    with patch("app.services.job_verdict.call_llm", return_value=json.dumps(reply)):
        return judge_job(job, RESUME, [])


@pytest.mark.parametrize("rule", [
    "Freshers with strong AI projects are encouraged to apply", "Prompt Engineering and AI-assisted development",  # no rule at all
    "B.Tech in Computer Science", "Degree in CSE or a related field",  # the same field as the resume
    "A Master's degree is preferred", "Experience: 0-2 years, freshers welcome"])
def test_a_quote_without_a_failed_rule_cannot_force_a_skip(rule):
    verdict = judge(rule)
    assert verdict.decision == "apply" and not verdict.dealbreakers


@pytest.mark.parametrize("rule", [
    "6+ years of experience", "3–6 years in data science, 2 years with LLMs", "PhD in Computer Science or a related field",
    "B.Tech/M.Tech from IITs, NITs, BITS or IIITs", "B.Tech CSE, 2024 batch only", "Must have a valid US work permit"])
def test_real_rules_still_force_a_skip(rule):
    assert judge(rule).decision == "skip"


def test_a_small_gap_in_experience_is_a_maybe():
    verdict = judge("1-3 years of experience")
    assert verdict.decision == "maybe" and verdict.dealbreakers[0].close


@pytest.mark.parametrize("text, years", [("3-6 years, at least 2 years with LLMs", 3), ("10+ yrs", 10), ("0 to 2 years", 0), ("Python", None)])
def test_years_asked(text, years):
    assert years_asked(text) == years


def test_things_a_resume_cannot_show_do_not_lower_the_score():
    extra = [("Communication skills", "Good communication"), ("Willingness to travel", "Travel to schools")]
    verdict = judge("Freshers welcome", extra=extra)
    assert verdict.score == 5 and [r.requirement for r in verdict.requirements] == SKILLS


def test_years_are_not_counted_twice():
    verdict = judge("2 years of experience", extra=[("Experience", "2 years of experience")])
    assert verdict.decision == "maybe" and verdict.score == 5


# --- Jobs shown on a company's own site --------------------------------------

LINK = "https://www.netradyne.com/company/careers?gh_jid=47"


def read(answer, page="<body>Key skills: CUDA. Responsibilities. Qualifications.</body>"):
    def serve(request):
        return answer if request.url.host == "boards-api.greenhouse.io" else httpx.Response(200, html=page)
    with patch("app.services.safe_fetch.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]), \
         httpx.Client(transport=httpx.MockTransport(serve)) as client:
        return check_liveness(LINK, client)


def test_the_job_is_read_and_not_the_careers_page_around_it():
    found = read(httpx.Response(200, json={"title": "Sales Specialist", "absolute_url": LINK, "content": "3-5 years in sales enablement"}))
    assert found.status == "active" and found.description == "3-5 years in sales enablement"


@pytest.mark.parametrize("answer", [httpx.Response(404), httpx.Response(200, json={"absolute_url": "https://other.com/?gh_jid=47", "content": "x"})])
def test_an_unknown_job_is_not_closed_and_the_careers_page_is_not_used(answer):
    found = read(answer)
    assert (found.status, found.description) == ("unconfirmed", "")


def test_search_results_link_to_a_page_that_can_be_read():
    board = Board(ats="greenhouse", board="netradyne", name="Netradyne")
    job = {"id": 47, "title": "AI Engineer", "absolute_url": LINK}
    assert _read_opening(board, job).url == "https://job-boards.greenhouse.io/netradyne/jobs/47"
    own = "https://boards.greenhouse.io/netradyne/jobs/47"
    assert _read_opening(board, {**job, "absolute_url": own}).url == own


def test_running_again_reads_wrong_pages_again_and_forgets_old_answers(tmp_path):
    job = {"id": "1", "url": LINK, "company": "Netradyne", "title": "x", "description": "CUDA", "liveness": {}}
    (tmp_path / "jobs.json").write_text(json.dumps([job]))
    (tmp_path / "results.json").write_text("{}")
    found = read(httpx.Response(200, json={"title": "x", "absolute_url": LINK, "content": "Sales"}))
    with patch.object(accuracy, "check_liveness", return_value=found):
        accuracy._start_over(tmp_path)
    assert accuracy._jobs(tmp_path)[0]["description"] == "Sales" and not (tmp_path / "results.json").exists()
