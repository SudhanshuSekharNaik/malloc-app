"""
Apply-or-skip tests. HTTP is served by httpx.MockTransport and the LLM is
mocked, so these check our rules, not live job boards or model quality.
"""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.llm import LLMError
from app.main import app
from app.models import Memory
from app.services.job_verdict import judge_job, quote_in, verify_evidence
from app.services.liveness import Liveness, check_liveness, resolve_board_api

JOB = (
    "AI Engineer. You must have Python and FastAPI experience. "
    "Experience with Kubernetes is required. PyTorch is a plus. Full-time onsite in Pune."
)
RESUME = "Built FastAPI services in Python. Trained PyTorch vision models."


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def web(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def page(body, status=200):
    return web(lambda request: httpx.Response(status, text=body))


@pytest.fixture
def public_dns():
    with patch("app.services.safe_fetch.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]):
        yield


def req(name, job_quote, status, resume_quote=None, importance="must"):
    return {"requirement": name, "importance": importance, "job_quote": job_quote,
            "status": status, "resume_quote": resume_quote}


GOOD = [
    req("Python", "Python and FastAPI experience", "met", "FastAPI services in Python"),
    req("PyTorch", "PyTorch is a plus", "met", "PyTorch vision models", "nice"),
    req("FastAPI", "Python and FastAPI experience", "met", "Built FastAPI services"),
]


def judge(requirements, dealbreakers=(), preferences=(), job=JOB, **kwargs):
    reply = json.dumps({"requirements": requirements, "dealbreakers": list(dealbreakers)})
    with patch("app.services.job_verdict.call_llm", return_value=reply):
        return judge_job(job, RESUME, list(preferences), **kwargs)


# --- Liveness ---------------------------------------------------------------

@pytest.mark.parametrize("url,api", [
    ("https://boards.greenhouse.io/acme/jobs/123", "https://boards-api.greenhouse.io/v1/boards/acme/jobs/123"),
    ("https://jobs.lever.co/acme/ab-12/apply", "https://api.lever.co/v0/postings/acme/ab-12"),
    ("https://jobs.ashbyhq.com/acme/ab-12", "https://api.ashbyhq.com/posting-api/job-board/acme"),
])
def test_board_urls_map_to_fixed_api_hosts(url, api):
    assert resolve_board_api(url)["api"] == api


@pytest.mark.parametrize("url", [
    "https://boards.greenhouse.io.evil.com/acme/jobs/123",
    "https://jobs.lever.co/..%2F..%2Fadmin/ab-12",
    "https://example.com/jobs/1",
])
def test_unsupported_or_unsafe_urls_have_no_board(url):
    assert resolve_board_api(url) is None


def test_greenhouse_live_job_returns_description():
    body = {"title": "ML Engineer", "company_name": "Acme", "content": "&lt;p&gt;Python needed&lt;/p&gt;"}
    res = check_liveness("https://boards.greenhouse.io/acme/jobs/1", web(lambda r: httpx.Response(200, json=body)))
    assert (res.status, res.company, res.description) == ("active", "Acme", "Python needed")


def test_greenhouse_404_is_closed():
    assert check_liveness("https://boards.greenhouse.io/acme/jobs/1", page("", 404)).status == "closed"


def test_lever_api_404_falls_back_to_the_page(public_dns):
    def handler(request):
        if request.url.host == "api.lever.co":
            return httpx.Response(404)
        return httpx.Response(200, text="<main>We are hiring a backend engineer to build our APIs in Python.</main>")
    assert check_liveness("https://jobs.lever.co/acme/ab-12", web(handler)).status == "unconfirmed"


def test_ashby_job_listed_on_board_is_active():
    body = {"jobs": [{"id": "ab-12", "title": "AI Engineer", "descriptionPlain": "Python"}]}
    res = check_liveness("https://jobs.ashbyhq.com/acme/AB-12", web(lambda r: httpx.Response(200, json=body)))
    assert (res.status, res.role_title) == ("active", "AI Engineer")


@pytest.mark.parametrize("body,status", [
    ("<main>This job is no longer available.</main>", "closed"),
    ("<main>The position has been filled</main>", "closed"),
    ("<main>This position is no longer available in the EU, but remains open in India.</main>", "unconfirmed"),
    ("<main>This role is closed to agencies.</main>", "unconfirmed"),
    ("<main>We review on a rolling basis until the position has been filled.</main>", "unconfirmed"),
    ("<main>We review applications until <b>the position has been filled</b>.</main>", "unconfirmed"),
    ("<main>We keep accepting applications until the role is closed.</main>", "unconfirmed"),
    ("<main>You will get an email if the position has been filled.</main>", "unconfirmed"),
    ("<main>AI Engineer. Sorry, this job has expired.</main>", "closed"),
    ("<main><h1>AI Engineer</h1><p>No longer accepting applications</p></main>", "closed"),
    ('<script type="application/ld+json">{"@type":"JobPosting","validThrough":"2020-01-01"}</script>', "closed"),
    ('<script type="application/ld+json">{"@type":"JobPosting","validThrough":"2999-01-01"}</script>', "active"),
])
def test_page_signals(public_dns, body, status):
    assert check_liveness("https://example.com/job", page(body)).status == status


@pytest.mark.parametrize("url", ["http://127.0.0.1/admin", "http://169.254.169.254/latest", "file:///etc/passwd"])
def test_private_addresses_are_never_requested(url):
    def handler(request):
        raise AssertionError("must not be requested")
    assert check_liveness(url, web(handler)).status == "unconfirmed"


def test_redirect_to_private_address_is_blocked():
    requested = []

    def handler(request):
        requested.append(request.headers["host"])
        return httpx.Response(302, headers={"location": "http://127.0.0.1/"})

    def dns(host, port, **kwargs):
        return [(0, 0, 0, "", ("127.0.0.1" if host == "127.0.0.1" else "93.184.216.34", port))]

    with patch("app.services.safe_fetch.socket.getaddrinfo", side_effect=dns):
        assert check_liveness("https://example.com/job", web(handler)).status == "unconfirmed"
    assert requested == ["example.com"]


@pytest.mark.parametrize("response", [
    httpx.Response(302), httpx.Response(304),
    httpx.Response(200, text='<script type="application/ld+json">{"@graph": null}</script>'),
])
def test_odd_pages_are_unconfirmed(public_dns, response):
    assert check_liveness("https://example.com/job", web(lambda r: response)).status == "unconfirmed"


@pytest.mark.parametrize("url,body", [
    ("https://boards.greenhouse.io/acme/jobs/1", []),
    ("https://boards.greenhouse.io/acme/jobs/1", {"title": "Dev", "content": 5}),
    ("https://jobs.ashbyhq.com/acme/ab-12", {"jobs": [None]}),
    ("https://jobs.lever.co/acme/ab-12", {"text": "Dev", "lists": ["a"]}),
])
def test_odd_board_data_falls_back_to_the_page(public_dns, url, body):
    def handler(request):
        if "api" in request.headers["host"]:
            return httpx.Response(200, json=body)
        return httpx.Response(200, text="<main>This job has expired.</main>")
    assert check_liveness(url, web(handler)).status == "closed"


def test_unknown_company_is_left_blank_so_the_user_is_asked(public_dns):
    res = check_liveness("https://example.com/job", page("<main>Apply now</main>"))
    assert (res.company, res.role_title) == ("", "")


# --- Verdict rules ----------------------------------------------------------

def test_quote_needs_whole_words():
    assert quote_in("Java", "Java and SQL")
    assert not quote_in("Java", "JavaScript and SQL")


def test_strong_evidence_means_apply():
    verdict = judge(GOOD)
    assert (verdict.decision, verdict.score) == ("apply", 5.0)


def test_invented_resume_evidence_counts_as_missing():
    verdict = judge(GOOD + [req("Kubernetes", "Experience with Kubernetes is required", "met", "Ran Kubernetes clusters")])
    assert verdict.requirements[-1].status == "missing"
    assert verdict.score == 3.8  # 7 of 10 points
    assert verdict.decision == "maybe"


def test_unrelated_resume_quotes_cannot_prove_skills():
    verdict = judge([
        req("Kubernetes", "Experience with Kubernetes is required", "met", "in"),
        req("FastAPI", "Python and FastAPI experience", "met", "vision models"),
        req("PyTorch", "PyTorch is a plus", "met", "PyTorch vision models", "nice"),
    ])
    assert [r.status for r in verdict.requirements] == ["missing", "partial", "met"]
    assert verdict.decision == "skip"


TOOLS = "Experience with pandas, NumPy, OpenCV, Jupyter, SQL, or related data and ML tooling"
SKILLS = "Skills: PyTorch, YOLOv8, OpenCV, Pandas, NumPy. Comfortable with data."


@pytest.mark.parametrize("status,quote", [
    ("met", "Pandas, NumPy and OpenCV, Jupyter"),  # real skills in a different order, plus one that is not there
    ("missing", None),                             # overlooked by the model
])
def test_listed_tools_in_the_resume_are_not_called_missing(status, quote):
    item = {"requirements": [req("Data tooling", TOOLS, status, quote)]}
    found = verify_evidence(item, TOOLS, SKILLS, [])[0][0]
    assert found.status == "met"
    assert "OpenCV" in found.resume_quote and "Jupyter" not in found.resume_quote


def test_generic_words_do_not_count_as_evidence():
    job = "Comfortable working with data, design or research"
    found = verify_evidence({"requirements": [req("Data", job, "missing")]}, job, SKILLS, [])[0][0]
    assert found.status == "missing"


def test_repeated_requirement_counts_once():
    assert judge([GOOD[0]] * 3).decision == "unknown"


def test_invented_requirement_is_dropped():
    verdict = judge(GOOD + [req("Rust", "Rust is mandatory", "missing")])
    assert len(verdict.requirements) == 3


def test_too_little_evidence_is_not_scored():
    verdict = judge(GOOD[:2])
    assert (verdict.decision, verdict.score) == ("unknown", None)


def test_conflict_with_saved_preference_means_skip():
    conflict = {"reason": "Onsite, but you want remote.", "job_quote": "onsite in Pune", "preference_id": 1}
    verdict = judge(GOOD, [conflict], ["Only wants remote roles"])
    assert verdict.decision == "skip"
    assert verdict.dealbreakers[0].preference == "Only wants remote roles"


def test_invented_dealbreakers_are_dropped():
    made_up = {"reason": "Needs 10 years.", "job_quote": "10 years required", "preference_id": None}
    bad_id = {"reason": "Onsite.", "job_quote": "onsite in Pune", "preference_id": 7}
    assert judge(GOOD, [made_up, bad_id]).decision == "apply"


def test_scam_signs_stop_an_apply():
    verdict = judge(GOOD, job=JOB + " A registration fee applies.")
    assert verdict.decision == "maybe"
    assert verdict.scam_flags


def test_closed_job_skips_without_calling_llm():
    closed = Liveness(status="closed", evidence="gone", source="job page")
    with patch("app.services.job_verdict.call_llm") as llm:
        assert judge_job("", RESUME, [], closed).decision == "skip"
    llm.assert_not_called()


@pytest.mark.parametrize("llm", [{"side_effect": LLMError("down")}, {"return_value": "not json"},
                                 {"return_value": '{"a":' + "[" * 100000 + "}"}])
def test_llm_failure_gives_no_fake_score(llm):
    with patch("app.services.job_verdict.call_llm", **llm):
        verdict = judge_job(JOB, RESUME, [])
    assert (verdict.decision, verdict.score) == ("unknown", None)


# --- Endpoint ---------------------------------------------------------------

def test_endpoint_sends_only_this_users_memories(login):
    other, me = TestClient(app), TestClient(app)
    with SessionLocal() as db:
        for visitor, fact in ((other, "Wants night shifts"), (me, "Wants remote roles")):
            db.add(Memory(user_id=login(visitor, db).id, memory_type="semantic", content=fact,
                          importance=0.9, confidence=0.9))
        db.commit()

    reply = json.dumps({"requirements": GOOD, "dealbreakers": []})
    with patch("app.services.job_verdict.call_llm", return_value=reply) as llm:
        resp = me.post("/api/verdict", json={"job_text": JOB, "resume_text": RESUME})
    assert resp.status_code == 200
    assert resp.json()["decision"] == "apply"
    prompt = llm.call_args.args[0][0]["content"]
    assert "Wants remote roles" in prompt
    assert "Wants night shifts" not in prompt


@pytest.mark.parametrize("body", [{"resume_text": RESUME}, {"job_text": JOB}])
def test_endpoint_needs_a_job_and_a_resume(body):
    assert TestClient(app).post("/verdict", json=body).status_code == 400
