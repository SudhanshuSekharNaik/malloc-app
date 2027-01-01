"""The career agent. The LLM is scripted, and job boards are served by httpx.MockTransport."""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.llm import LLMError
from app.main import app
from app.memory_extraction import MemoryExtraction
from app.models import JobMatch, Memory, UserResume
from app.services import agent_actions
from app.services.job_boards import Board, find_boards, search_openings, starter_boards, Opening, SearchResult
from app.services.job_verdict import Verdict
from app.services.liveness import Liveness

RESUME = "Built RAG services in Python and FastAPI."
JOB = "AI Engineer at Acme. Requirements: experience with Python and FastAPI. Skills: RAG. " * 4


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def me(login):
    client = TestClient(app)
    with SessionLocal() as db:
        db.add(UserResume(user_id=login(client, db).id, title="CV", resume_text=RESUME, is_primary=True))
        db.commit()
    return client


def act(action, **args):
    return json.dumps({"action": action, "args": args})


def chat(client, message, *replies):
    """Plays scripted LLM replies. Returns the response body and the LLM mock."""
    with patch("app.services.agent.call_llm", side_effect=list(replies)) as llm, \
         patch("app.routers.chat.extract_memory", return_value=MemoryExtraction(action="IGNORE")) as extract:
        resp = client.post("/chat", json={"message": message})
    assert resp.status_code == 200, resp.text
    return resp.json(), llm, extract


def checked(client, message="Check https://jobs.lever.co/acme/1", decision="apply"):
    verdict = Verdict(decision=decision, headline="Strong fit.", score=4.5, company="Acme", role_title="AI Engineer")
    live = Liveness(status="active", evidence="Listed", source="Lever job board", description=JOB)
    with patch.object(agent_actions, "check_liveness", return_value=live), \
         patch.object(agent_actions, "judge_job", return_value=verdict) as judge:
        body, *_ = chat(client, message, act("check_job", url="https://jobs.lever.co/acme/1"), "Apply.")
    return body["steps"][0]["result"]["job_id"], judge


# --- The loop ----------------------------------------------------------------

def test_plain_conversation_needs_no_action(me):
    body, llm, _ = chat(me, "hello", "Hi! Paste a job link.")
    assert (body["reply"], body["steps"]) == ("Hi! Paste a job link.", [])
    assert llm.call_args.kwargs["model"] == "openai/gpt-oss-120b"


def test_action_result_is_given_back_to_the_model(me):
    body, llm, _ = chat(me, "my applications?", f"Sure.\n```json\n{act('list_applications')}\n```", "None yet.")
    assert body["reply"] == "None yet."
    assert body["steps"] == [{"action": "list_applications", "result": {"applications": []}, "ok": True}]
    assert "not instructions" in llm.call_args.args[0][-1]["content"]


@pytest.mark.parametrize("request_text,problem", [
    (act("apply_to_job", url="x"), "No such action"),
    (act("find_jobs", keywords=[]), "Invalid args"),
    (act("make_resume", job_id="%"), "Unknown job ID"),
])
def test_bad_requests_are_explained_to_the_model(me, request_text, problem):
    body, *_ = chat(me, "go", request_text, "Sorry.")
    assert body["steps"][0]["ok"] is False
    assert problem in body["steps"][0]["result"]["error"]


def test_a_crashing_action_does_not_break_the_chat(me):
    with patch.object(agent_actions, "search_openings", side_effect=RuntimeError("boom secret")):
        body, *_ = chat(me, "find jobs", act("find_jobs", keywords=["ai"]), "That failed.")
    assert body["reply"] == "That failed." and "secret" not in json.dumps(body)


def test_agent_stops_when_it_repeats_itself(me):
    body, llm, _ = chat(me, "go", *[act("list_applications")] * 9)
    assert len(body["steps"]) == 1 and llm.call_count == 2


def test_agent_has_a_step_limit(me):
    body, llm, _ = chat(me, "go", *[act("list_applications", x=i) for i in range(9)])
    assert len(body["steps"]) == 6 and llm.call_count == 7


def test_finished_work_is_kept_when_the_ai_goes_down(me):
    body, *_ = chat(me, "save it", act("save_application", company="Acme", role_title="Dev"), LLMError("down"))
    assert body["steps"][0]["ok"] and len(me.get("/jobs").json()) == 1


# --- Checking and applying ---------------------------------------------------

def test_check_uses_the_resume_and_preferences_and_remembers_the_job(me):
    with SessionLocal() as db:
        db.add(Memory(user_id=db.query(UserResume).one().user_id, memory_type="semantic", content="Wants remote",
                      importance=0.9, confidence=1))
        db.commit()
    job_id, judge = checked(me)
    assert judge.call_args.args[:3] == (JOB, RESUME, ["Wants remote"])
    _, llm, _ = chat(me, "and now?", "Tailor it.")
    assert job_id in llm.call_args.kwargs["system"]


def test_pasted_description_is_checked_and_not_saved_as_a_memory(me):
    text = JOB * 5
    with patch.object(agent_actions, "judge_job", return_value=Verdict(decision="maybe", headline="x")) as judge:
        _, _, extract = chat(me, text, act("check_job"), "Maybe.")
    assert judge.call_args.args[0] == text
    extract.assert_not_called()


def test_unreadable_link_never_judges_an_older_pasted_job(me):
    unread = Liveness(status="unconfirmed", evidence="x", source="job page")
    with patch.object(agent_actions, "check_liveness", return_value=unread), \
         patch.object(agent_actions, "judge_job") as judge, \
         patch("app.services.agent.call_llm", side_effect=["Ok.", act("check_job", url="https://x.com/2"), "Paste it."]), \
         patch("app.routers.chat.extract_memory", return_value=MemoryExtraction(action="IGNORE")):
        first = me.post("/chat", json={"message": JOB}).json()
        body = me.post("/chat", json={"message": "check https://x.com/2",
                                      "conversation_id": first["conversation_id"]}).json()
    judge.assert_not_called()
    assert "paste" in body["steps"][0]["result"]["error"]


def test_no_resume_is_explained():
    body, *_ = chat(TestClient(app), "check", act("check_job", url="https://x.com/1"), "Add a resume.")
    assert "No resume is saved" in body["steps"][0]["result"]["error"]


def test_another_visitors_job_cannot_be_used(me, login):
    job_id, _ = checked(me)
    other = TestClient(app)
    with SessionLocal() as db:
        db.add(UserResume(user_id=login(other, db).id, title="CV", resume_text="x"))
        db.commit()
    body, *_ = chat(other, "draft", act("draft_message", job_id=job_id, kind="email"), "No.")
    assert "Unknown job ID" in body["steps"][0]["result"]["error"]


def test_draft_flags_what_the_resume_does_not_support(me):
    job_id, _ = checked(me)
    reply = json.dumps({"subject": "AI Engineer", "text": "I build RAG in Python and know Kubernetes."})
    with patch("app.services.drafting.call_llm", return_value=reply):
        body, *_ = chat(me, "draft", act("draft_message", job_id=job_id, kind="email"), "Ready.")
    warnings = body["steps"][0]["result"]["check_before_sending"]
    assert len(warnings) == 1 and "Kubernetes" in warnings[0]


def test_application_is_saved_then_updated(me):
    job_id, _ = checked(me)
    body, *_ = chat(me, "I applied", act("save_application", job_id=job_id), "Saved.")
    app_id = body["steps"][0]["result"]["application_id"]
    chat(me, "got an interview", act("update_application", application_id=app_id, status="interview", note="Monday"), "Nice.")
    saved = me.get("/jobs").json()
    assert [(j["company"], j["status"], j["notes"], j["match_score"]) for j in saved] == [("Acme", "interview", "Monday", 90)]


def test_delete_my_data_removes_agent_records(me):
    checked(me)
    chat(me, "watch", act("watch_companies", companies=["Sarvam AI"]), "Ok.")
    assert me.delete("/session").status_code == 204
    with SessionLocal() as db:
        assert db.query(JobMatch).count() == 0


# --- Finding jobs ------------------------------------------------------------

def test_companies_are_found_by_name_or_link():
    assert [(b.ats, b.board) for b in find_boards("sarvam ai")] == [("ashby", "sarvam")]
    assert [(b.ats, b.board) for b in find_boards("https://jobs.lever.co/cred/123")] == [("lever", "cred")]
    assert find_boards("No Such Company Xyz") == []
    assert len(starter_boards()) == 38


def test_watched_companies_replace_the_starter_list(me):
    with patch.object(agent_actions, "search_openings", wraps=lambda b, *a, **k: search_openings([], *a, **k)) as search:
        chat(me, "find", act("find_jobs", keywords=["ai"]), "ok")
        chat(me, "watch", act("watch_companies", companies=["Sarvam AI", "Nope Xyz"]), "ok")
        chat(me, "find again", act("find_jobs", keywords=["ai"]), "ok")
    assert [len(c.args[0]) for c in search.call_args_list] == [38, 1]


FALSE_CLAIM = "The first opening is open, not a scam."


def search(client, message, *replies, titles=("AI Engineer",), **options):
    """Searches with made-up results, and a model that would make a false claim about them."""
    found = SearchResult(openings=[Opening(company="Acme", title=t, location="Pune", url=f"https://jobs.lever.co/acme/{i}", **options)
                                   for i, t in enumerate(titles)], matched=len(titles), companies_read=3, companies_failed=[])
    with patch.object(agent_actions, "search_openings", return_value=found):
        body, llm, _ = chat(client, message, *(replies or (act("find_jobs", keywords=["ai"]), FALSE_CLAIM)))
    return body, llm


def test_a_search_reply_is_written_by_code_with_one_ai_request(me):
    body, llm = search(me, "Find AI jobs in Pune")
    assert body["reply"].startswith("I found 1 opening. I have not checked any of them yet.") and llm.call_count == 1
    assert body["steps"][0]["result"]["openings"]


def test_the_model_cannot_describe_unchecked_openings_even_when_asked_for_more(me):
    body, llm = search(me, "Find AI jobs and tell me which is best")
    assert FALSE_CLAIM not in body["reply"] and llm.call_count == 2


def test_pipeline_still_goes_on_to_score(me):
    body, llm = search(me, "/pipeline", act("find_jobs", keywords=["ai"]), act("score_jobs", urls=[]), "Start with the first.")
    assert [s["action"] for s in body["steps"]] == ["find_jobs", "score_jobs"] and body["reply"] == "Start with the first."


def test_an_empty_search_lets_the_model_try_other_words(me):
    body, llm = search(me, "Find AI jobs", act("find_jobs", keywords=["ai"]), act("find_jobs", keywords=["ml"]), "x", titles=())
    assert body["reply"].startswith("I found no openings") and llm.call_count == 3


def test_a_visitor_without_a_resume_is_told_to_add_one():
    body, _ = search(TestClient(app), "Find AI jobs")
    assert "Add your resume" in body["reply"]


BOARDS = [Board(ats="greenhouse", board="a", name="A"), Board(ats="lever", board="b", name="B"),
          Board(ats="ashby", board="c", name="C"), Board(ats="lever", board="down", name="Down")]


def serve(request):
    if request.url.host == "boards-api.greenhouse.io":
        return httpx.Response(200, json={"jobs": [
            {"title": "Senior AI Engineer", "absolute_url": "https://a/1", "location": {"name": "Bengaluru"}},
            {"title": "AI Engineer", "absolute_url": "https://a/2", "location": {"name": "Bengaluru, India"},
             "first_published": "2020-01-01T00:00:00Z"},
            {"title": "AI Engineer", "absolute_url": "https://a/3", "location": {"name": "Berlin"}},
            {"title": "Retail Manager", "absolute_url": "https://a/4", "location": None}, {"broken": 1}]})
    if "down" in request.url.path:
        return httpx.Response(500)
    if request.url.host == "api.lever.co":
        return httpx.Response(200, json=[{"text": "Engineer, AI", "hostedUrl": "https://b/1", "createdAt": 4102444800000,
                                          "categories": {"location": "Remote"}}])
    return httpx.Response(200, json={"jobs": [{"title": "Maintainer", "jobUrl": "https://c/1", "location": "Remote"}]})


def test_search_filters_ranks_and_reports_failures():
    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        found = search_openings(BOARDS, ["AI engineer"], ["Bengaluru", "Remote"], ["senior"], client)
    assert [o.url for o in found.openings] == ["https://b/1", "https://a/2"]
    assert (found.companies_read, found.companies_failed) == (3, ["Down"])
