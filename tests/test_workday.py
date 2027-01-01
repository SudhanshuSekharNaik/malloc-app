"""Workday career sites: search, place filters, dates, and whether a job is still open."""
import json
from unittest.mock import patch

import httpx
import pytest

from app.services import workday
from app.services.board_registry import Board
from app.services.job_boards import _new_client, find_boards, search_openings
from app.services.liveness import check_liveness, resolve_board_api

NVIDIA = Board(ats="workday", board="nvidia/wd5/NVIDIAExternalCareerSite", name="NVIDIA")
JOB = "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite/job/India-Bengaluru/AI-Engineer_JR1"
FACETS = [{"facetParameter": "jobFamily", "values": [{"id": "x", "descriptor": "India Sales", "count": 900}]},
          {"facetParameter": "locationMainGroup", "values": [
              {"facetParameter": "locationHierarchy1", "descriptor": "Country", "values": [
                  {"id": "in", "descriptor": "India", "count": 40}, {"id": "us", "descriptor": "US, Indiana", "count": 70}]},
              {"facetParameter": "locations", "descriptor": "City", "values": [
                  {"id": "blr", "descriptor": "India, Bengaluru", "count": 30}]}]}]


def posting(title, number, place="Bengaluru", posted="Posted Today"):
    return {"title": title, "externalPath": f"/job/India-Bengaluru/{title.replace(' ', '-')}_JR{number}",
            "locationsText": place, "postedOn": posted}


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(workday, "PAUSE", 0)
    monkeypatch.setattr(workday, "RETRY_AFTER", 0)


def find(keywords, locations, postings, facets=FACETS, status=200):
    """Searches a fake Workday site. Returns the result and the requests it received."""
    asked = []

    def serve(request):
        asked.append(json.loads(request.content))
        return httpx.Response(status, json={"total": 1, "facets": facets, "jobPostings": postings})
    client = httpx.Client(transport=httpx.MockTransport(serve))
    return search_openings([NVIDIA], keywords, locations, [], client), asked


def test_jobs_are_filtered_by_country_on_the_site():
    found, asked = find(["AI engineer", "ML engineer"], ["India", "Bengaluru", "Remote"],
                        [posting("AI Engineer", 1), posting("Cook", 2)])
    assert [(o.title, o.company, o.location, o.url, o.is_new) for o in found.openings] == [
        ("AI Engineer", "NVIDIA", "Bengaluru, India", JOB, True)]
    assert [(a["searchText"], a["appliedFacets"]) for a in asked] == [
        ("", {}), ("AI engineer", {"locationHierarchy1": ["in"]}), ("ML engineer", {"locationHierarchy1": ["in"]})]
    assert {a["limit"] for a in asked} == {20}


def test_city_falls_back_to_the_country_when_the_site_hides_it():
    _, asked = find(["AI"], ["Hyderabad"], [])
    assert asked[1]["appliedFacets"] == {"locationHierarchy1": ["in"]}


def test_place_goes_in_the_search_text_when_there_is_no_filter():
    found, asked = find(["AI"], ["Berlin"], [posting("AI Engineer", 1)])
    assert asked[1]["searchText"] == "AI Berlin" and asked[1]["appliedFacets"] == {}
    assert found.openings == []


def test_job_in_several_places_is_kept_when_the_site_matched_the_city():
    facets = [{"facetParameter": "locations", "values": [{"id": "hyd", "descriptor": "India, Hyderabad", "count": 3}]}]
    found, _ = find(["AI"], ["Hyderabad"], [posting("AI Engineer", 1, place="3 Locations")], facets)
    assert found.openings[0].location == "India Bengaluru and other places"


@pytest.mark.parametrize("label, new", [("Posted Yesterday", True), ("Posted 6 Days Ago", True),
                                        ("Posted 9 Days Ago", False), ("Posted 30+ Days Ago", False), ("", False)])
def test_posting_age(label, new):
    found, _ = find(["AI"], [], [posting("AI Engineer", 1, posted=label)])
    assert found.openings[0].is_new is new


@pytest.mark.parametrize("status, tries", [(429, 2), (503, 2), (403, 1), (404, 1)])
def test_only_a_busy_site_is_asked_again_and_only_once(status, tries):
    found, asked = find(["AI", "ML"], ["India"], [], status=status)
    assert found.companies_failed == ["NVIDIA"] and len(asked) == tries


def test_search_goes_on_without_the_place_filter_when_the_site_refuses_it():
    asked = []

    def serve(request):
        asked.append(json.loads(request.content))
        if asked[-1]["appliedFacets"]:
            return httpx.Response(400, json={})
        return httpx.Response(200, json={"facets": FACETS, "jobPostings": [posting("AI Engineer", 1, "Bengaluru, India"), posting("AI Engineer", 2, "Texas")]})
    found = search_openings([NVIDIA], ["AI"], ["India"], [], httpx.Client(transport=httpx.MockTransport(serve)))
    assert [o.location for o in found.openings] == ["Bengaluru, India"] and asked[-1]["searchText"] == "AI India"


def test_cookies_are_not_carried_from_one_company_to_the_next():
    with _new_client() as client:
        client._transport = httpx.MockTransport(lambda r: httpx.Response(200, headers={"set-cookie": "a=1; Domain=myworkdayjobs.com"}))
        client._mounts = {}
        client.get("https://one.wd5.myworkdayjobs.com/")
        assert "cookie" not in client.get("https://two.wd5.myworkdayjobs.com/").request.headers


def test_companies_are_found_by_name_or_link():
    assert [b.board for b in find_boards("nvidia")] == [NVIDIA.board]
    for link in (JOB, "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite?q=ai"):
        assert find_boards(link) == [NVIDIA]


@pytest.mark.parametrize("url", ["https://evil.com/nvidia.wd5.myworkdayjobs.com/x/job/a/b_1", "http://a.wd5.myworkdayjobs.com/x/job/a/b_1",
                                 "https://a.wd5.myworkdayjobs.com.evil.com/x/job/a/b_1", "https://a.wd5.myworkdayjobs.com/x/job/%2e%2e/b_1"])
def test_only_real_workday_links_are_asked_directly(url):
    assert resolve_board_api(url) is None


def check(status, body, link=JOB):
    asked = []

    def serve(request):
        asked.append(str(request.url))
        return httpx.Response(status, json=body) if "/wday/" in str(request.url) else httpx.Response(200, text="<html></html>")
    with patch("app.services.safe_fetch.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]):
        return check_liveness(link, httpx.Client(transport=httpx.MockTransport(serve))), asked


def test_open_job_gives_its_description():
    info = {"title": "AI Engineer", "jobDescription": "<p>Needs <b>Python</b></p>", "location": "India, Bengaluru",
            "additionalLocations": ["India, Pune"], "timeType": "Full time"}
    live, asked = check(200, {"jobPostingInfo": info}, f"{JOB}/apply?source=x")
    assert (live.status, live.company, live.role_title) == ("active", "NVIDIA", "AI Engineer")
    assert live.description.startswith("Location: India, Bengaluru, India, Pune\nType: Full time\n") and "Python" in live.description
    assert asked == ["https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/job/India-Bengaluru/AI-Engineer_JR1"]


@pytest.mark.parametrize("status, body, expected", [
    (404, {}, "closed"), (403, {"errorCode": "S22"}, "closed"), (403, {"errorCode": "S21"}, "unconfirmed"), (403, [], "unconfirmed"),
    (429, {}, "unconfirmed"), (200, {}, "unconfirmed")])
def test_only_proof_of_removal_means_closed(status, body, expected):
    assert check(status, body)[0].status == expected
