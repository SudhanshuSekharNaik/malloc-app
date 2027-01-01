"""Interview practice: questions, honest feedback, and who can use which job."""
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.llm import LLMError
from app.main import app
from app.models import JobMatch, UserResume
from app.services.interview import give_feedback, write_questions

RESUME = "Built a retrieval service in Python over 5,000 documents. Trained image models."
POSTING = "We need someone to run machine learning systems for our support team."
ANSWER = "I built a retrieval service in Python over 5,000 documents, and it answers only from the pages it finds."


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
        jobs = [JobMatch(user_id=user.id, company="Acme", role_title=role, job_description=text, match_score=90, verdict="apply", analysis_json="{}")
                for role, text in (("AI Engineer", POSTING), ("AI Engineer", POSTING), ("Closed job", ""))]
        db.add_all(jobs)
        db.commit()
        client.job_id = jobs[0].id
    return client


def ai(reply):
    return patch("app.services.interview.call_llm", return_value=json.dumps(reply))


def question(text="Why this role?", kind="about you", quote=""):
    return {"question": text, "kind": kind, "quote": quote}


def check(status="yes", quote="retrieval service in Python", tip="Say more."):
    return {"status": status, "quote": quote, "tip": tip}


def reply(checks=None, mistakes=(), better=""):
    return {"checks": checks or [check()] * 4, "mistakes": list(mistakes), "better_answer": better}


def test_questions_show_only_real_sources():
    asked = [question(quote="run machine learning systems"), question(quote="Trained image models"), question(quote="Loves golf"),
             {"question": "x", "kind": "trick"}]
    with ai({"questions": asked}):
        found = write_questions("AI Engineer", POSTING, RESUME)
    assert [(q.source, q.quote) for q in found] == [("job", "run machine learning systems"), ("resume", "Trained image models"), ("", "")]


def test_too_few_questions_are_refused():
    with ai({"questions": [question()]}), pytest.raises(ValueError):
        write_questions("AI Engineer", POSTING, RESUME)


def test_praise_without_proof_is_lowered():
    with ai(reply([check(), check(quote="I led a team"), check("partly", ""), check("no", "")])):
        checks = give_feedback("How?", "technical", ANSWER, "AI Engineer", RESUME).checks
    assert [(c.status, bool(c.quote)) for c in checks] == [("yes", True), ("partly", False), ("partly", False), ("no", False)]
    assert checks[3].name == "Mentions a limit or trade-off"


@pytest.mark.parametrize("better, kept", [("I built a Python retrieval service over 5,000 documents.", True),
                                          ("I built it on Kubernetes.", False), ("I cut costs by 40%.", False)])
def test_better_answer_cannot_add_facts(better, kept):
    with ai(reply(better=better)):
        assert bool(give_feedback("How?", "technical", ANSWER, "AI Engineer", RESUME).better_answer) is kept


def test_mistakes_must_quote_the_answer():
    mistakes = [{"quote": "only from the pages it finds", "correction": "a"}, {"quote": "Java is Python", "correction": "b"}]
    with ai(reply(mistakes=mistakes)):
        assert [m.correction for m in give_feedback("How?", "technical", ANSWER, "AI Engineer", RESUME).mistakes] == ["a"]


def test_jobs_are_listed_once_and_only_with_a_description(me):
    assert [j["name"] for j in me.get("/interview/jobs").json()] == ["AI Engineer, Acme"]
    assert TestClient(app).get("/interview/jobs").json() == []


def test_full_round(me):
    with ai({"questions": [question()] * 5}) as llm:
        assert len(me.post("/interview/questions", json={"job_id": me.job_id}).json()) == 5
    assert POSTING in llm.call_args.args[0][0]["content"] and RESUME in llm.call_args.args[0][0]["content"]
    with ai(reply()):
        result = me.post("/interview/feedback", json={"role": "AI Engineer", "question": "Why?", "kind": "about you", "answer": ANSWER}).json()
    assert [c["status"] for c in result["checks"]] == ["yes"] * 4


@pytest.mark.parametrize("path, body, status", [
    ("questions", {}, 400), ("questions", {"role": "  "}, 400), ("questions", {"job_id": "missing"}, 404),
    ("feedback", {"role": "x", "question": "Why?", "kind": "about you", "answer": "Because."}, 400),
    ("feedback", {"role": "x", "question": "Why?", "kind": "trick", "answer": ANSWER}, 422)])
def test_bad_requests_never_reach_the_ai(me, path, body, status):
    with patch("app.services.interview.call_llm") as llm:
        assert me.post(f"/interview/{path}", json=body).status_code == status
    llm.assert_not_called()


def test_another_visitor_cannot_use_my_job(me):
    assert TestClient(app).post("/interview/questions", json={"job_id": me.job_id}).status_code == 404


@pytest.mark.parametrize("problem, status", [({"side_effect": LLMError("down")}, 503), ({"return_value": "no json"}, 502),
                                             ({"return_value": '{"checks": []}'}, 502)])
def test_ai_trouble_gives_a_clear_error(me, problem, status):
    with patch("app.services.interview.call_llm", **problem):
        resp = me.post("/interview/feedback", json={"role": "x", "question": "Why?", "kind": "about you", "answer": ANSWER})
    assert resp.status_code == status and "Try again" in resp.json()["detail"]
