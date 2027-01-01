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
    return f"{text}, {country}" if country and not is_in(text, [country]) else text


def read_workday(client: httpx.Client, board: str, keywords: list[str], locations: list[str]) -> list[dict]:
    """Raises when the site can't be read at all. A failure part of the way keeps what was found."""
    tenant, server, site = board.split("/")

    def search(text: str, filters: dict) -> dict:
        body = {"appliedFacets": filters, "limit": PAGE_SIZE, "offset": 0, "searchText": text}
        return client.post(f"{_api(board)}/jobs", json=body).raise_for_status().json()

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
        for number, keyword in enumerate(list(dict.fromkeys(keywords))[:MAX_SEARCHES] or [""]):
            if number or places:
                time.sleep(PAUSE)
            text = keyword if filters or not places else f"{keyword} {places[0]}".strip()
            try:
                page = search(text, filters)
            except httpx.HTTPError:
                if not number:
                    raise
                break
            for job in page.get("jobPostings") or []:
                if job.get("title") and str(job.get("externalPath", "")).startswith("/job/"):
                    jobs.setdefault(job["externalPath"], {
                        "title": job["title"], "location": _location(job, country), "posted": _posted(job.get("postedOn") or ""),
                        "place_confirmed": confirmed,
                        "url": f"https://{tenant}.{server}.myworkdayjobs.com/{site}{job['externalPath']}"})
    return list(jobs.values())
