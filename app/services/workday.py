"""
Reads openings from company career sites that run on Workday.

It asks the same public search that the site's own page uses, a few requests per
company, under an honest name. A company that refuses is reported, not worked
around. The data format follows career-ops' Workday provider (MIT).
"""
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Iterator, Optional
from urllib.parse import unquote

import httpx

from app.services.places import INDIAN_CITIES, is_in

PAGE_SIZE = 20  # Workday returns nothing at all for a larger page
MAX_SEARCHES = 4
PAUSE = 0.3
# All companies share Workday's servers, so only a few are asked at once.
AT_ONCE = threading.Semaphore(4)
RETRY_AFTER = 2.0
RETRY_ON = (429, 500, 502, 503, 504)
BOARD_LINK = re.compile(r"https://([\w-]+)\.(wd[\w-]*)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w.~-]+)(?:/(job/[^?#]+?))?/?(?:[?#].*)?")
SEVERAL_PLACES = re.compile(r"\d+ locations?", re.IGNORECASE)


def read_link(url: str) -> Optional[dict]:
    """Splits a Workday link into its board and, for a single job, its API address."""
    match = BOARD_LINK.fullmatch(url.strip())
    if not match or match[3] == "wday":
        return None
    tenant, server, site, job = match.groups()
    if job and (".." in unquote(job) or not re.fullmatch(r"[\w%.,~()'/-]+", job)):
        return None
    job = re.sub(r"/apply(?:/.*)?$", "", job) if job else None
    board = f"{tenant}/{server}/{site}"
    return {"board": board, "job": job, "api": f"{_api(board)}/{job}" if job else None}


def _api(board: str) -> str:
    tenant, server, site = board.split("/")
    return f"https://{tenant}.{server}.myworkdayjobs.com/wday/cxs/{tenant.replace('-', '_')}/{site}"


def _facet_values(facets: list[dict], parameter: str = "") -> Iterator[tuple[str, dict]]:
    """Walks the filter lists, which can be nested, as (filter name, value)."""
    for facet in facets:
        name = facet.get("facetParameter") or parameter
        if facet.get("id") and name:
            yield name, facet
        yield from _facet_values(facet.get("values") or [], name)


def _place_filter(facets: list[dict], places: list[str]) -> dict[str, list[str]]:
    """The one filter that covers the most jobs in these places, such as the country over a city."""
    found: dict[str, dict[str, int]] = {}
    for name, value in _facet_values(facets):
        if re.search("location|country|region|city", name, re.IGNORECASE) and is_in(str(value.get("descriptor")), places):
            found.setdefault(name, {})[value["id"]] = value.get("count") or 0
    if not found:
        return {}
    best = max(found, key=lambda name: sum(found[name].values()))
    return {best: list(found[best])}


def _posted(label: str) -> Optional[datetime]:
    """Reads "Posted 3 Days Ago". "30+ Days Ago" gives no date."""
    days = {"posted today": 0, "posted yesterday": 1}.get(label.strip().lower())
    if days is None:
        match = re.search(r"\b(\d+) days? ago", label, re.IGNORECASE)
        if not match:
            return None
        days = int(match[1])
    return datetime.now(timezone.utc) - timedelta(days=days)


def _location(job: dict, country: str) -> str:
    text = (job.get("locationsText") or "").strip()
    in_path = re.match(r"/job/([^/]+)/", job["externalPath"])
    if not text or SEVERAL_PLACES.fullmatch(text):
        first = unquote(in_path[1]).replace("-", " ") if in_path else ""
        text = f"{first} and other places" if first and text else first or text
    text = " ".join(text.split())
    return f"{text}, {country}" if country and not is_in(text, [country]) else text


def _ask(client: httpx.Client, url: str, body: dict) -> dict:
    """Asks again once when the site is busy, after the wait it asks for (up to ten seconds)."""
    for last in (False, True):
        try:
            resp = client.post(url, json=body, headers={"Accept": "application/json"})
            if last or resp.status_code not in RETRY_ON:
                return resp.raise_for_status().json()
            wait = resp.headers.get("retry-after", "")
        except httpx.TransportError:
            if last:
                raise
            wait = ""
        time.sleep(min(float(wait), 10) if wait.isdigit() else RETRY_AFTER)
    raise AssertionError("unreachable")


def read_workday(client: httpx.Client, board: str, keywords: list[str], locations: list[str], pages: int = 1) -> list[dict]:
    """Raises when the site can't be read at all. A failure part of the way keeps what was found."""
    tenant, server, site = board.split("/")

    def search(text: str, filters: dict, page: int = 0) -> dict:
        return _ask(client, f"{_api(board)}/jobs",
                    {"appliedFacets": filters, "limit": PAGE_SIZE, "offset": page * PAGE_SIZE, "searchText": text})

    # "Remote" alone is a place. Next to a country it would pull in remote jobs from everywhere.
    places = [p for p in locations if p.lower() != "remote"] or locations
    in_india = any(p.lower() in INDIAN_CITIES | {"india"} for p in places)
    jobs: dict[str, dict] = {}
    with AT_ONCE:
        filters, country, confirmed = {}, "", False
        if places:
            facets = search("", {}).get("facets") or []
            filters = _place_filter(facets, places)
            confirmed = bool(filters)  # the site itself matched the places asked for
            if not filters and in_india:  # the list of cities can be cut short
                filters = _place_filter(facets, ["India"])
            country = "India" if filters and in_india else ""
        keywords = list(dict.fromkeys(keywords))[:MAX_SEARCHES] or [""]
        if filters:
            try:
                first = search(keywords[0], filters)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (400, 422):
                    raise
                filters, country, confirmed = {}, "", False  # this site refuses the filter, so put the place in the words
        for number, keyword in enumerate(keywords):
            text = keyword if filters or not places else f"{keyword} {places[0]}".strip()
            for page in range(pages):
                if number == page == 0 and filters:
                    found = first
                else:
                    time.sleep(PAUSE)
                    try:
                        found = search(text, filters, page)
                    except (httpx.HTTPError, ValueError):
                        if jobs or number or page:
                            return list(jobs.values())
                        raise
                postings = found.get("jobPostings") or []
                for job in postings:
                    if job.get("title") and str(job.get("externalPath", "")).startswith("/job/"):
                        jobs.setdefault(job["externalPath"], {
                            "title": job["title"], "location": _location(job, country), "posted": _posted(job.get("postedOn") or ""),
                            "place_confirmed": confirmed,
                            "url": f"https://{tenant}.{server}.myworkdayjobs.com/{site}{job['externalPath']}"})
                if len(postings) < PAGE_SIZE:
                    break
    return list(jobs.values())
