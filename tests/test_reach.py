"""Reach out: only published contacts, only backed-up claims, and no bulk or repeat sending."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import dns.resolver
import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import JobApplication, OutreachMessage, TailoredResumeFile, UserGmailToken, UserResume
from app.services import company_site
from app.services.cold_outreach import analyse, write_first_message
from app.services.company_site import Email, Page, Site, SiteError, accepts_mail, base_domain, company_address, read_company_site

RESUME = "Asha Rao\nBuilt image models in PyTorch for tongue photos, reaching 90% accuracy."
HOME = """<title>Kaveri Labs</title><p>Kaveri Labs builds medical imaging software for clinics across India, used every day by doctors.</p>
<a href="/careers">Careers</a> <a href="/about-us">About</a> <a href="/secret-team">Team</a> <a href="https://other.com/contact">Partner</a>
<footer>hello@kaveri.in, privacy@kaveri.in, noreply@kaveri.in <img src="logo@2x.png"></footer>"""
PAGES = {
    "/": HOME,
    "/contact": "<p>Write to us.</p>",
    "/careers": '<p>Send your CV.</p><a href="mailto:Careers@kaveri.in?subject=Hi">Apply</a> <a href="https://jobs.lever.co/kaveri">Jobs</a>',
    "/about-us": "<p>Meera Nair, Co-founder and CTO. Write to meera@kaveri.in or kaveri.hr@gmail.com</p><p>ravi [at] kaveri [dot] in</p>",
    "/secret-team": "<p>hidden@kaveri.in</p>",
    "/robots.txt": "User-agent: *\nDisallow: /secret-team",
}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    company_site._recent.clear()
    monkeypatch.setattr(company_site, "PAUSE", 0)
    monkeypatch.setattr("app.services.safe_fetch.socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 443))])


def read(pages=PAGES, address="kaveri.in"):
    asked = []

    def serve(request):
        asked.append(request.url.path)
        body = pages.get(request.url.path)
        return httpx.Response(200, text=body, headers={"content-type": "text/html"}) if body else httpx.Response(404)
    return read_company_site(address, httpx.Client(transport=httpx.MockTransport(serve))), asked


# --- Reading the site --------------------------------------------------------

def test_only_published_contacts_are_kept_in_order():
    site, asked = read()
    assert [(e.address, e.kind, e.own_domain) for e in site.emails] == [
        ("Careers@kaveri.in", "careers", True), ("meera@kaveri.in", "person", True), ("hello@kaveri.in", "general", True),
        ("kaveri.hr@gmail.com", "person", False)]
    assert site.emails[0].source == "https://kaveri.in/careers"
    assert site.job_board == "https://jobs.lever.co/kaveri" and site.careers_page == "https://kaveri.in/careers"
    assert "/secret-team" not in asked  # robots.txt says no


def test_site_that_refuses_programs_is_left_alone():
    with pytest.raises(SiteError, match="asks programs not to read"):
        read({**PAGES, "/robots.txt": "User-agent: *\nDisallow: /"})


def test_empty_site_is_explained():
    with pytest.raises(SiteError, match="almost no text"):
        read({"/": "<div id=root></div>"})


@pytest.mark.parametrize("text", ["Kaveri Labs", "https://www.linkedin.com/company/x", "https://jobs.lever.co/cred", "ftp://a.com", "localhost", "http://127.0.0.1"])
def test_only_company_websites_are_accepted(text):
    with pytest.raises(SiteError):
        company_address(text)


def test_company_address_and_domain():
    assert company_address("www.acme.co.in/jobs/5") == "https://www.acme.co.in"
    assert [base_domain(h) for h in ("careers.acme.co.in", "www.acme.com", "acme.ai:443")] == ["acme.co.in", "acme.com", "acme.ai"]


@pytest.mark.parametrize("result, expected", [({"side_effect": dns.resolver.NXDOMAIN}, False), ({"side_effect": dns.resolver.LifetimeTimeout}, None),
                                              ({"return_value": []}, False)])
def test_mail_check_never_overclaims(result, expected):
    with patch("app.services.company_site.dns.resolver.resolve", **result):
        assert accepts_mail("kaveri.in") is expected


# --- What the AI may say -----------------------------------------------------

SITE = Site(domain="kaveri.in", url="https://kaveri.in", pages=[
    Page(url="https://kaveri.in/", kind="home", text="Kaveri Labs builds medical imaging software using Kubernetes."),
    Page(url="https://kaveri.in/about", kind="about", text="Meera Nair, Co-founder and CTO. Ravi Das, Head of Talent.")],
    emails=[Email(address="meera@kaveri.in", kind="person", source="https://kaveri.in/about", own_domain=True)])


def ai(reply):
    return patch("app.services.cold_outreach.call_llm", return_value=json.dumps(reply))


def analysis(**changes):
    return {"name": "Kaveri Labs", "facts": [{"label": "Products", "value": "imaging", "quote": "medical imaging software"},
                                             {"label": "Size", "value": "500 people", "quote": "500 people work here"}],
            "people": [{"name": "Meera Nair", "title": "Co-founder and CTO", "quote": "Meera Nair, Co-founder and CTO"},
                       {"name": "Ravi Das", "title": "Head of Talent", "quote": "Ravi Das, Head of Talent"},
                       {"name": "Ravi Das", "title": "CEO", "quote": "Ravi Das, Head of Talent"},
                       {"name": "Elon M", "title": "CEO", "quote": "Elon M, CEO"}],
            "matches": [{"point": "Imaging", "company_quote": "medical imaging software", "resume_quote": "Built image models in PyTorch"},
                        {"point": "x", "company_quote": "medical imaging software", "resume_quote": "Ran a hospital"}], **changes}


def test_unsupported_claims_about_the_company_are_dropped():
    with ai(analysis()):
        found = analyse(SITE, RESUME)
    assert [f.label for f in found.facts] == ["Products"]
    assert [(p.name, p.title, p.email) for p in found.people] == [("Meera Nair", "Co-founder and CTO", "meera@kaveri.in"), ("Ravi Das", "Head of Talent", "")]
    assert len(found.matches) == 1 and found.advice == "reach out" and found.matches[0].source == "https://kaveri.in/"


def test_advice_without_a_match_or_resume():
    with ai(analysis(matches=[], name="Invented Inc")):
        weak = analyse(SITE, RESUME)
        assert (weak.advice, weak.name) == ("weak fit", "Kaveri") and analyse(SITE, "").advice == "no resume"


def test_draft_flags_company_skills_and_invented_numbers():
    text = "Hello, I ran Kubernetes for 7 years and built image models in PyTorch."
    with ai({"subject": "Imaging\nwork", "text": text, "used": [{"company_quote": "medical imaging software", "resume_quote": "Built image models in PyTorch"},
                                                                {"company_quote": "made up", "resume_quote": "Built image models in PyTorch"}, "junk"]}):
        draft = write_first_message(SITE, "Kaveri Labs", RESUME, "ML Engineer", "email", None)
    assert draft["subject"] == "Imaging work" and len(draft["used"]) == 1
    flags = " ".join(draft["check_before_sending"])
    assert "company's website" in flags and "7 years" in flags and "PyTorch" not in flags


# --- Sending -----------------------------------------------------------------

@pytest.fixture
def me(login):
    client = TestClient(app)
    with SessionLocal() as db:
        user = login(client, db)
        content = {"name": "Asha Rao", "experience": [{"heading": "Intern"}]}
        pdf = TailoredResumeFile(user_id=user.id, company="Acme", content_json=json.dumps(content))
        db.add_all([UserResume(user_id=user.id, title="CV", resume_text=RESUME, is_primary=True), pdf])
        db.commit()
        client.user_id, client.pdf_id = user.id, pdf.id
    return client


def connect_gmail(me):
    with SessionLocal() as db:
        db.add(UserGmailToken(user_id=me.user_id, access_token="t", email="a@b.com", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()


def message(**changes):
    return {"to": "careers@kaveri.in", "subject": "Imaging work", "text": "Hello, I build image models. Are you open to early-career people?",
            "sent_by": "me", "company": "Kaveri Labs", "role": "ML Engineer", "domain": "kaveri.in", **changes}


def gmail():
    return patch("app.routers.reach.send_gmail_message", return_value={"message_id": "1"})


def test_send_once_then_one_follow_up(me):
    connect_gmail(me)
    with gmail() as sent:
        first = me.post("/reach/send", json=message(sent_by="gmail", resume_id=me.pdf_id)).json()
        assert sent.call_args.kwargs["attachment_bytes"].startswith(b"%PDF") and sent.call_args.kwargs["attachment_filename"] == "Asha_Rao_Resume.pdf"
        again = me.post("/reach/send", json=message(sent_by="gmail", to="hello@kaveri.in"))
        assert again.status_code == 409 and "careers@kaveri.in" in again.json()["detail"]
        job = me.get("/jobs").json()[0]
        assert (job["status"], job["company"], bool(job["follow_up_date"])) == ("contacted", "Kaveri Labs", True)

        with ai({"subject": "", "text": "Hi, just checking on my note below. Is a no fine too?"}):
            draft = me.post(f"/reach/follow-up/{first['application_id']}/draft").json()
        assert (draft["subject"], draft["to"]) == ("Re: Imaging work", "careers@kaveri.in")
        follow_up = {"to": draft["to"], "subject": draft["subject"], "text": draft["text"], "sent_by": "gmail"}
        assert me.post(f"/reach/follow-up/{first['application_id']}/send", json=follow_up).status_code == 200
        assert me.post(f"/reach/follow-up/{first['application_id']}/send", json=follow_up).status_code == 409
    assert sent.call_count == 2 and me.get("/jobs").json()[0]["follow_up_date"] is None


def test_nothing_is_saved_when_sending_fails(me):
    assert me.post("/reach/send", json=message(sent_by="gmail")).status_code == 401
    connect_gmail(me)
    with patch("app.routers.reach.send_gmail_message", side_effect=RuntimeError("secret detail")):
        resp = me.post("/reach/send", json=message(sent_by="gmail"))
    assert resp.status_code == 502 and "secret" not in resp.text and me.get("/jobs").json() == []


def test_existing_application_is_noticed(me):
    me.post("/jobs", json={"company": "KAVERI labs", "role_title": "Intern"})
    assert me.post("/reach/send", json=message()).status_code == 409
    assert me.post("/reach/send", json=message(again=True)).status_code == 200


def test_daily_limit(me):
    for i in range(10):
        assert me.post("/reach/send", json=message(company=f"C{i}", domain=f"c{i}.com")).status_code == 200
    assert me.post("/reach/send", json=message(company="C11", domain="c11.com")).status_code == 429


@pytest.mark.parametrize("change", [{"to": "a@b.com, c@d.com"}, {"to": "a@b.com\nBcc: c@d.com"}, {"to": "nobody"}, {"text": "hi"}, {"sent_by": "bot"}])
def test_bad_messages_are_refused(me, change):
    assert me.post("/reach/send", json=message(**change)).status_code == 422


def test_others_cannot_use_my_records(me):
    sent = me.post("/reach/send", json=message()).json()
    stranger = TestClient(app)
    assert stranger.post(f"/reach/follow-up/{sent['application_id']}/draft").status_code == 404
    assert stranger.get("/reach/resumes").json() == [] and len(me.get("/reach/resumes").json()) == 1


def test_delete_my_data_removes_messages(me):
    me.post("/reach/send", json=message())
    me.delete("/session")
    with SessionLocal() as db:
        assert db.query(OutreachMessage).count() == db.query(JobApplication).count() == 0


def test_find_puts_everything_together(me):
    with patch("app.routers.reach.read_recent_site", return_value=SITE), patch("app.routers.reach.accepts_mail", return_value=None), ai(analysis()):
        found = me.post("/reach/find", json={"website": "kaveri.in"}).json()
    assert found["emails"][0]["accepts_mail"] is None and found["openings"] == {"count": None, "jobs": []} and found["earlier_contact"] is None
    with patch("app.routers.reach.read_recent_site", side_effect=SiteError("Why")):
        assert me.post("/reach/find", json={"website": "kaveri.in"}).json()["detail"] == "Why"
