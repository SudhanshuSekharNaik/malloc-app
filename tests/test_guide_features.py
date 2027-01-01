"""Tailored PDF, scoring several jobs, title ideas, form answers, job alerts and Indian job sites."""
import io
import json
import re
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.database import Base, SessionLocal, engine
from app.main import app
from app.memory_extraction import MemoryExtraction
from app.models import JobMatch, UserResume
from app.services import agent_actions, job_sites
from app.services.applying import answer_form, read_form_questions
from app.services.ats_checker import calculate_ats_audit
from app.services.career_ideas import suggest_titles
from app.services.job_boards import Board, search_openings
from app.services.job_sites import read_linkedin_alert
from app.services.job_verdict import Verdict
from app.services.liveness import Liveness
from app.services.resume_pdf import render_resume
from app.services.resume_tailor import TailoredContent, tailor_resume, verify

RESUME = """Asha Rao
asha@example.com | +91 98765 43210 | Bhubaneswar
SKILLS
Python, FastAPI, Docker, PyTorch
EXPERIENCE
AI Engineer Intern
BabyCo Private Limited | May 2026 – Aug 2026
– Built a retrieval service over 5,000 documents in Python and
FastAPI for the support team.
– Trained image models reaching 90% accuracy with PyTorch.
– Wrote weekly status reports for the whole engineering team.
EDUCATION
B.Tech in Information Technology, 2026"""


def tailored(**changes):
    return {
        "name": "Asha Rao", "contact": ["asha@example.com", "fake@evil.com"],
        "summary": "AI engineer who builds Python services.",
        "skills": [{"group": "Core", "items": ["Python", "Kubernetes", "Python"]}],
        "experience": [{
            "heading": "AI Engineer Intern", "organisation": "BabyCo Private Limited", "dates": "May 2026 – Aug 2026",
            "location": "London", "bullets": [
                {"source": "Built a retrieval service over 5,000 documents in Python and FastAPI for the support team.",
                 "text": "Built a Python and FastAPI retrieval service over 5,000 documents for the support team."},
                {"source": "Trained image models reaching 90% accuracy with PyTorch.",
                 "text": "Trained image models reaching 97% accuracy with PyTorch."},
                {"source": "Led a team of 20 engineers.", "text": "Led a team of 20 engineers."}]},
            {"heading": "CTO", "organisation": "Google", "bullets": []}],
        "projects": [], "education": [{"heading": "B.Tech in Information Technology", "dates": "2026"}],
        "certifications": ["AWS Certified"], **changes}


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def me(login):
    client = TestClient(app)
    with SessionLocal() as db:
        user = login(client, db)
        db.add(UserResume(user_id=user.id, title="CV", resume_text=RESUME, is_primary=True))
        job = JobMatch(user_id=user.id, job_url="https://boards.greenhouse.io/acme/jobs/1", company="Acme",
                       role_title="AI Engineer", job_description="Needs Python", match_score=90, verdict="apply",
                       analysis_json="{}")
        db.add(job)
        db.commit()
        client.job_id = job.id[:8]
    return client


def run(client, action, message="go", **args):
    """Runs one action through the chat and returns its step."""
    replies = [json.dumps({"action": action, "args": args}), "Done."]
    with patch("app.services.agent.call_llm", side_effect=replies), \
         patch("app.routers.chat.extract_memory", return_value=MemoryExtraction(action="IGNORE")):
        return client.post("/chat", json={"message": message}).json()["steps"][0]


# --- Tailored resume ---------------------------------------------------------

def test_invented_resume_content_is_removed_or_restored():
    result = verify(TailoredContent.model_validate(tailored()), RESUME)
    content = result.content
    assert content.contact == ["asha@example.com"]
    assert content.skills[0].items == ["Python"]
    assert content.certifications == []
    assert [e.organisation for e in content.experience] == ["BabyCo Private Limited"]
    assert content.experience[0].location == ""
    bullets = [b.text for b in content.experience[0].bullets]
    assert bullets == ["Built a Python and FastAPI retrieval service over 5,000 documents for the support team.",
                       "Trained image models reaching 90% accuracy with PyTorch."]
    assert (len(result.changes), result.kept_original) == (1, 1)
    assert result.left_out == ["Wrote weekly status reports for the whole engineering team."]


def test_a_skill_cannot_move_into_a_bullet_that_never_mentioned_it():
    data = tailored()
    data["experience"][0]["bullets"][1]["text"] = "Trained and deployed image models with PyTorch and Docker, 90% accuracy."
    assert verify(TailoredContent.model_validate(data), RESUME).kept_original == 1


def test_summary_with_an_invented_claim_is_dropped():
    data = tailored(summary="AI engineer with 6 years of Kubernetes.")
    assert verify(TailoredContent.model_validate(data), RESUME).content.summary == ""


@pytest.mark.parametrize("reply", [tailored(name="Someone Else"), tailored(experience=[]), {"experience": "none"}])
def test_unusable_resume_replies_are_refused(reply):
    with patch("app.services.resume_tailor.call_llm", return_value=json.dumps(reply)), pytest.raises(ValueError):
        tailor_resume(RESUME, "Python", "AI Engineer")


def test_pdf_text_can_be_read_by_hiring_software():
    content = verify(TailoredContent.model_validate(tailored()), RESUME).content
    content.experience[0].bullets[0].text += " Saved ₹5 <lakh> & more → great"
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(render_resume(content))).pages)
    raw = text
    assert "\x7f" not in raw
    text = " ".join(text.split())
    for expected in ("Asha Rao", "asha@example.com", "EXPERIENCE", "May 2026 – Aug 2026", "Rs 5 <lakh> & more -> great"):
        assert expected in text
    checks = {c.name: c.status for c in calculate_ats_audit(raw, "Asha_Rao_Resume.pdf").rule_based_checks}
    assert checks["standard_sections"] == checks["multi_column_tables"] == "pass"


def test_only_the_owner_can_download_the_pdf(me):
    with patch("app.services.resume_tailor.call_llm", return_value=json.dumps(tailored())):
        step = run(me, "make_resume", job_id=me.job_id)
    resp = me.get(step["result"]["download"])
    assert resp.content.startswith(b"%PDF") and "Asha_Rao_Acme_Resume.pdf" in resp.headers["content-disposition"]
    assert TestClient(app).get(step["result"]["download"]).status_code == 404
    me.delete("/session")
    assert me.get(step["result"]["download"]).status_code == 404


# --- Scoring several jobs ----------------------------------------------------

def test_jobs_are_ranked_and_unreadable_links_reported(me):
    found = {"https://a.com/1": ("maybe", 3.2), "https://a.com/2": ("apply", 4.6), "https://a.com/3": ("skip", 4.9)}

    def live(url):
        text = "" if url.endswith("/4") else url
        return Liveness(status="unconfirmed", evidence="x", source="job page", description=text)

    def judge(text, resume, preferences, liveness, url):
        return Verdict(decision=found[url][0], score=found[url][1], headline="x")

    with patch.object(agent_actions, "check_liveness", side_effect=live), \
         patch.object(agent_actions, "judge_job", side_effect=judge):
        result = run(me, "score_jobs", urls=[*found, "https://a.com/4"])["result"]
    assert [j["job_url"] for j in result["jobs"]] == ["https://a.com/2", "https://a.com/1", "https://a.com/3"]
    assert result["could_not_read"] == ["https://a.com/4"]


def test_search_marks_jobs_that_were_already_checked(me):
    def serve(request):
        return httpx.Response(200, json={"jobs": [{"title": "AI Engineer", "location": None,
                                                   "absolute_url": "https://boards.greenhouse.io/acme/jobs/1"}]})
    client = httpx.Client(transport=httpx.MockTransport(serve))
    with patch.object(agent_actions, "search_openings",
                      lambda boards, *a, **k: search_openings([Board(ats="greenhouse", board="acme", name="Acme")], *a, client, **k)):
        assert run(me, "find_jobs", keywords=["ai"])["result"]["openings"][0]["earlier_verdict"] == "apply"


# --- Form answers and titles -------------------------------------------------

def test_real_form_questions_are_read_from_greenhouse():
    def serve(request):
        assert request.url.params["questions"] == "true"
        return httpx.Response(200, json={"questions": [
            {"label": "Why us?", "fields": [{"values": []}]},
            {"label": "Need a visa?", "fields": [{"values": [{"label": "Yes"}, {"label": "No"}]}]}]})
    questions = read_form_questions("https://boards.greenhouse.io/acme/jobs/1", httpx.Client(transport=httpx.MockTransport(serve)))
    assert questions == ["Why us?", "Need a visa? (options: Yes, No)"]
    assert read_form_questions("https://jobs.lever.co/acme/1") == []


def test_unknown_answers_stay_empty_and_personal_questions_are_skipped():
    job = {"role_title": "AI Engineer", "company": "Acme", "description": "Needs Kubernetes"}
    reply = json.dumps({"answers": {"1": "I built services in Python with Kubernetes.", "2": ""}})
    with patch("app.services.applying.call_llm", return_value=reply) as llm:
        answers = answer_form(job, ["Why you?", "Gender", "Expected salary?", "Aadhaar number"], RESUME, "")
    assert [a["question"] for a in answers] == ["Why you?", "Expected salary?"]
    assert "Kubernetes" in answers[0]["check_before_sending"][0] and answers[1]["answer"] == ""
    assert "Gender" not in llm.call_args.args[0][0]["content"]


def test_common_questions_are_used_when_the_form_is_hidden(me):
    with patch.object(agent_actions, "read_form_questions", return_value=[]), \
         patch("app.services.applying.call_llm", return_value='{"answers": {}}'):
        assert run(me, "prepare_application", job_id=me.job_id)["result"]["source"] == "common questions"


def test_titles_need_support_from_the_resume():
    titles = [{"title": "ML Engineer", "kind": "same work", "resume_quote": "Trained image models"},
              {"title": "Chef", "kind": "change of direction", "resume_quote": "Cooked for 100 guests"}]
    with patch("app.services.career_ideas.call_llm", return_value=json.dumps({"titles": titles})):
        assert [t["title"] for t in suggest_titles(RESUME, "")] == ["ML Engineer"]


# --- LinkedIn alerts and Indian sites ----------------------------------------

ALERT = """Your job alert for AI Engineer
AI Engineer
Acme
Bengaluru, India
This company is actively hiring
View job: https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc&refId=1
---------------------------------
ML Intern
Beta Labs
Remote
View job: https://www.linkedin.com/comm/jobs/view/4012345679?x=1
"""


def test_linkedin_alert_is_read_without_visiting_linkedin(me):
    assert read_linkedin_alert(ALERT) == [
        {"title": "AI Engineer", "company": "Acme", "location": "Bengaluru, India",
         "url": "https://www.linkedin.com/jobs/view/4012345678"},
        {"title": "ML Intern", "company": "Beta Labs", "location": "Remote",
         "url": "https://www.linkedin.com/jobs/view/4012345679"}]
    assert run(me, "read_job_alert", message=ALERT)["result"]["matched"] == 2
    assert run(me, "read_job_alert", message="hello")["ok"] is False


CARD = """<div class="individual_internship"><h2 class="job-internship-name"><a href="/job/detail/ai-engineer-123456">AI Engineer</a></h2>
<p class="company-name"> Acme </p><p class="row-1-item locations"><a>Bangalore</a></p></div>"""


def serve_sites(request):
    if request.url.host == "internshala.com":
        return httpx.Response(200, json={"internship_list_html": CARD})
    raise AssertionError(f"Unexpected request to {request.url}")


def test_indian_sites_are_searched_politely(monkeypatch):
    monkeypatch.setattr(job_sites, "PAUSE", 0)
    requested = []
    transport = httpx.MockTransport(lambda r: requested.append(str(r.url)) or serve_sites(r))
    boards = [Board(ats=s, board=s, name=n) for s, n in job_sites.SITES.items()]
    found = search_openings(boards, ["AI engineer"], ["Bengaluru", "Remote"], [], httpx.Client(transport=transport))
    assert {(o.company, o.location, o.site) for o in found.openings} == {
        ("Acme", "Bangalore", "Internshala")}
    assert requested[0] == "https://internshala.com/jobs_ajax/ai-engineer-jobs-in-bengaluru/"


def test_a_site_that_is_no_longer_read_is_reported_without_a_request():
    client = httpx.Client(transport=httpx.MockTransport(serve_sites))
    found = search_openings([Board(ats="instahyre", board="instahyre", name="Instahyre")], ["AI"], [], [], client)
    assert found.companies_failed == ["Instahyre"]


def search_titles(titles, **options):
    """Searches fake Greenhouse boards given as {company: [titles]}."""
    def serve(request):
        name = request.url.path.split("/")[3]
        return httpx.Response(200, json={"jobs": [
            {"title": t, "location": {"name": "India"}, "absolute_url": f"https://boards.greenhouse.io/{name}/jobs/{i}"}
            for i, t in enumerate(titles[name])]})
    boards = [Board(ats="greenhouse", board=name, name=name) for name in titles]
    client = httpx.Client(transport=httpx.MockTransport(serve))
    return [(o.company, o.title) for o in search_openings(boards, ["engineer"], ["India"], [], client, **options).openings]


def test_fresher_search_hides_senior_roles_and_puts_early_ones_first():
    titles = ["Sr Data Engineer", "LMTS - Lead AI/ML Engineer", "PRINCIPAL ENGINEER, ASIC DESIGN", "Staff Engineer", "Engineer III",
              "Engineering Manager, Engineer Tools", "AI Engineer", "Graduate Engineer Trainee"]
    assert search_titles({"acme": titles}, level="fresher") == [("acme", "Graduate Engineer Trainee"), ("acme", "AI Engineer")]
    assert len(search_titles({"acme": titles})) == len(titles)


@pytest.mark.parametrize("title, kept", [
    ("Software Engineer - AI Developer Tools - 7+ yrs", False), ("Engineer, 3-5 years", False), ("Data Engineer 3 - PySpark", False),
    ("Engineer II", False), ("AI Engineer (3+ yoe)", False), ("Engineer L4", False), ("Engineer, Level 3", False), ("Mid Level Engineer", False),
    ("Experienced Engineer", False), ("Associate Director, Engineering (Engineer)", False), ("Lead Engineer Intern", True), ("Staff Engineer (New Grad)", True),
    ("Graduate Engineer Trainee, 2 year program", True), ("Engineer, 5+ years (Graduate)", False),
    ("Senior Engineer - Any Graduate", False), ("Engineer, Campus Recruitment Manager", False), ("Senior Engineer Manager, Internship Program", False),
    ("Head of Graduate Engineer Programmes", False), ("Engineer, Product Manager Internship", True), ("AI Engineer (0-2 years)", True), ("Engineer, 1 year", True), ("Engineer, 2027 batch", True), ("AI Engineer", True)])
def test_fresher_search_reads_experience_in_the_title(title, kept):
    assert bool(search_titles({"acme": [title]}, level="fresher")) is kept


def test_the_same_job_posted_twice_is_shown_once():
    assert search_titles({"acme": ["AI Engineer", "AI Engineer", "ML Engineer"]}) == [("acme", "AI Engineer"), ("acme", "ML Engineer")]


def test_one_large_company_cannot_fill_the_list():
    found = search_titles({"big": [f"Engineer {n}" for n in range(20)], "small": ["Engineer"]})
    assert len(found) == 10 and ("small", "Engineer") in found[:3]




@pytest.mark.parametrize("phone, status", [
    ("+91 98765 43210", "pass"), ("9876543210", "pass"), ("(415) 555-0134", "pass"), ("2022 - 2026", "warn")])
def test_resume_check_reads_phone_numbers_in_any_grouping(phone, status):
    audit = calculate_ats_audit(f"Asha Rao asha@example.com\n{phone}\nSkills", "Asha_Resume.pdf")
    assert {c.name: c.status for c in audit.rule_based_checks}["contact_info"] == status


def test_page_loads_nothing_from_other_websites(me):
    for address in ("/", "/app"):
        page = me.get(address).text
        assert "malloc()" in page
        assert not re.search(r'<(?:script|link|img|iframe)[^>]*(?:src|href)="(?:https?:)?//', page)
    for path in ("tokens.css", "style.css", "landing.css", "landing.js", "motion.js", "app.js", "agent-cards.js", "icons.svg", "favicon.svg",
                 "vendor/hairline.js", "fonts/host-grotesk.woff2"):
        assert me.get(f"/static/{path}").status_code == 200
