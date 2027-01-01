"""Company insights must come from the source text, and say so when there is none."""
import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.llm import LLMError
from app.main import app
from app.services.company_insights import check_url_company_alignment

client = TestClient(app)

ABOUT = (
    "Acme Robotics was founded in 2021 in Pune. We build warehouse robots used by 40 retailers. "
    "Engineers own projects end to end. We move fast and priorities change often."
)
REPLY = {
    "facts": [
        {"label": "Founded", "value": "2021", "quote": "founded in 2021 in Pune"},
        {"label": "Employees", "value": "5,000", "quote": "used by 40 retailers"},
        {"label": "Headquarters", "value": "Berlin", "quote": "based in Berlin"},
    ],
    "positives": [{"point": "Ownership", "quote": "Engineers own projects end to end"},
                  {"point": "Great pay", "quote": "top salaries"}],
    "concerns": [{"point": "Changing goals", "quote": "priorities change often"}],
    "interview": {"focus_areas": ["Robotics basics"], "questions_to_ask": [], "prep_tips": []},
}


def ask(path="/insights/analyze", reply=REPLY, **body):
    with patch("app.services.company_insights.call_llm", return_value=json.dumps(reply)) as llm:
        return client.post(path, json=body), llm


def test_only_facts_found_in_the_text_are_shown():
    resp, _ = ask(company="Acme Robotics", about_text=ABOUT)
    data = resp.json()
    assert [f["value"] for f in data["facts"]] == ["2021"]
    assert [p["point"] for p in data["positives"]] == ["Ownership"]
    assert [p["point"] for p in data["concerns"]] == ["Changing goals"]
    assert data["sources"] == ["the text you pasted"]


def test_company_without_any_text_gets_no_insights():
    resp, llm = ask(company="Unknown Company")
    assert resp.status_code == 422
    llm.assert_not_called()


def test_domain_typed_as_the_name_is_read_as_the_website():
    with patch("app.services.company_insights.fetch_company_web_data", return_value=(ABOUT, [], None)) as fetch:
        resp, _ = ask(company="acme.ai")
    fetch.assert_called_once_with("acme.ai", "acme.ai")
    assert resp.json()["sources"] == ["acme.ai"]


def test_alias_endpoint_works():
    resp, _ = ask("/api/company/insights", company="Acme", about_text=ABOUT)
    assert resp.status_code == 200


def test_ai_failure_is_reported():
    with patch("app.services.company_insights.call_llm", side_effect=LLMError("down")):
        assert client.post("/insights/analyze", json={"company": "Acme", "about_text": ABOUT}).status_code == 502


def test_empty_company_raises_400():
    assert client.post("/insights/analyze", json={"company": ""}).status_code == 400


def test_url_alignment_and_mismatch_detection():
    # 1. Accurate alignment
    aligned, warn = check_url_company_alignment("Stripe", "https://stripe.com")
    assert aligned is True
    assert warn is None

    aligned_tcs, warn_tcs = check_url_company_alignment("tcs", "https://www.tcs.com/")
    assert aligned_tcs is True
    assert warn_tcs is None

    # 2. Mismatch: User enters 'accenture' with 'https://stripe.com'
    misaligned, warn_msg = check_url_company_alignment("accenture", "https://stripe.com")
    assert misaligned is False
    assert warn_msg is not None
    assert "stripe.com" in warn_msg
    assert "accenture" in warn_msg
