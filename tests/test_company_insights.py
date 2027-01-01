"""Company insights must come from the source text, and say so when there is none."""
import json
from unittest.mock import patch

import pytest

from app.services.company_insights import NoCompanyTextError, check_url_company_alignment, get_company_insights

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


def ask(company, about=None, reply=REPLY):
    with patch("app.services.company_insights.call_llm", return_value=json.dumps(reply)):
        return get_company_insights(company, about_text=about)


def test_only_facts_found_in_the_text_are_shown():
    found = ask("Acme Robotics", ABOUT)
    assert [f.value for f in found.facts] == ["2021"]
    assert [p.point for p in found.positives] == ["Ownership"]
    assert [p.point for p in found.concerns] == ["Changing goals"]
    assert found.sources == ["the text you pasted"]


def test_company_without_any_text_gets_no_insights():
    with pytest.raises(NoCompanyTextError):
        ask("Unknown Company")


def test_domain_typed_as_the_name_is_read_as_the_website():
    with patch("app.services.company_insights.fetch_company_web_data", return_value=(ABOUT, [], None)) as fetch:
        assert ask("acme.ai").sources == ["acme.ai"]
    fetch.assert_called_once_with("acme.ai", "acme.ai")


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
