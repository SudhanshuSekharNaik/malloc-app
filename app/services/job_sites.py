"""
Reads openings from Internshala and Instahyre, two Indian job sites.

Only public listing pages are read, when the user asks, a few at a time and under
an honest name. Page formats follow career-ops' providers (MIT). Neither site
shows posting dates, so the user must confirm that a job is still open.
"""
import re
import time
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "malloc-career-agent/3.0 (personal job search; +https://github.com/SudhanshuSekharNaik/malloc-app)"
SITES = {"internshala": "Internshala", "instahyre": "Instahyre"}
INSTAHYRE_PAGES = 12  # 35 jobs a page
INTERNSHALA_SEARCHES = 6
PAUSE = 0.5
NOT_A_CITY = {"india", "remote", "anywhere", "work from home"}


def _slug(text: str) -> str:
    return quote(re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-"))


def _read_internshala(client: httpx.Client, keywords: list[str], locations: list[str]) -> list[dict]:
    cities = [place for place in locations if place.lower() not in NOT_A_CITY][:2]
    searches = [f"{_slug(k)}-jobs" + (f"-in-{_slug(city)}" if city else "") for k in keywords[:3] for city in (cities or [""])]
    jobs = {}
    for number, search in enumerate(searches[:INTERNSHALA_SEARCHES]):
        if number:
            time.sleep(PAUSE)
        page = client.get(f"https://internshala.com/jobs_ajax/{search}/").raise_for_status().json()
        soup = BeautifulSoup(page.get("internship_list_html") or "", "html.parser")
        for link in soup.select('a[href^="/job/detail/"]'):
            card = link.find_parent(class_=re.compile("individual_internship")) or link.find_parent("div")
            company = card.select_one(".company-name") if card else None
            places = [a.get_text(strip=True) for a in card.select(".locations a")] if card else []
            title = link.get_text(" ", strip=True)
            if title and company:
                jobs.setdefault(link["href"], {
                    "title": title, "company": company.get_text(" ", strip=True), "location": ", ".join(places),
                    "url": f"https://internshala.com{link['href']}"})
    return list(jobs.values())


def _read_instahyre(client: httpx.Client) -> list[dict]:
    jobs = []
    for page in range(INSTAHYRE_PAGES):
        if page:
            time.sleep(PAUSE)
        data = client.get(f"https://www.instahyre.com/api/v1/job_search?limit=35&offset={page * 35}").raise_for_status().json()
        for job in data["objects"]:
            url = str(job.get("public_url") or "")
            if job.get("title") and urlparse(url).hostname in ("www.instahyre.com", "instahyre.com"):
                jobs.append({"title": job["title"], "company": (job.get("employer") or {}).get("company_name") or "",
                             "location": str(job.get("locations") or "").replace("Work From Home", "Remote"), "url": url})
        if not (data.get("meta") or {}).get("next"):
            break
    return jobs


def read_site(client: httpx.Client, site: str, keywords: list[str], locations: list[str]) -> list[dict]:
    """Raises when the site cannot be read."""
    return _read_internshala(client, keywords, locations) if site == "internshala" else _read_instahyre(client)


LINKEDIN_JOB = re.compile(r"https://(?:[a-z]+\.)?linkedin\.com/(?:comm/)?jobs/view/(?:[^\s/?]*-)?(\d{6,})[^\s>)\]]*")
NOT_A_DETAIL = re.compile(r"^(?:view job|apply|see all|easy apply|actively|promoted|be an early|this company|\d+ |-{3,}|<|new$)", re.IGNORECASE)


def read_linkedin_alert(text: str) -> list[dict]:
    """Finds the jobs in a pasted LinkedIn alert email: title, company and place come just before each link."""
    jobs, start = {}, 0
    for match in LINKEDIN_JOB.finditer(text):
        lines = [line.strip() for line in text[start:match.start()].splitlines()]
        details = [line for line in lines if line and not NOT_A_DETAIL.match(line)][-3:]
        start = match.end()
        if len(details) >= 2:
            title, company, place = (details + [""])[:3]
            jobs.setdefault(match[1], {"title": title, "company": company, "location": place,
                                       "url": f"https://www.linkedin.com/jobs/view/{match[1]}"})
    return list(jobs.values())
