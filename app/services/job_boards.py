"""
Finds openings on company job boards.

Greenhouse, Lever and Ashby publish each company's openings as free JSON, so a
search costs no AI tokens. Company names are matched to boards with a registry
made by the career-ops contributors (see app/data/job_boards.tsv).
"""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

import httpx
from pydantic import BaseModel

from app.services.job_sites import SITES, USER_AGENT, read_site
from app.services.liveness import resolve_board

logger = logging.getLogger("memora.job_boards")

REGISTRY = Path(__file__).parent.parent / "data" / "job_boards.tsv"
LIST_API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
# Used until the user picks companies: teams that hire for AI and software in India.
STARTER_BOARDS = [
    ("ashby", "sarvam"), ("ashby", "atlan"), ("ashby", "composio"), ("ashby", "smallest"), ("ashby", "nanonets"),
    ("ashby", "spotdraft"), ("lever", "cred"), ("lever", "meesho"), ("lever", "mindtickle"), ("lever", "zeta"),
    ("lever", "hevodata"), ("greenhouse", "observeai"), ("greenhouse", "netradyne"), ("greenhouse", "groww"),
    ("greenhouse", "inmobi"), ("greenhouse", "databricks"),
]
NEW_FOR = timedelta(days=7)
MAX_RESULTS = 10


class Board(BaseModel):
    ats: str
    board: str
    name: str


class Opening(BaseModel):
    company: str
    title: str
    location: str = ""
    url: str
    posted: Optional[datetime] = None
    is_new: bool = False
    site: str = ""  # set for job sites that list many companies
    earlier_verdict: str = ""  # set when the user already checked this job


@lru_cache(maxsize=1)
def _registry() -> list[Board]:
    rows = (line.split("\t") for line in REGISTRY.read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
    return [Board(ats=ats, board=board, name=name) for ats, board, name in rows]


def _simple(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_boards(company: str) -> list[Board]:
    """Matches a job board link or a company name. Exact names come first."""
    linked = resolve_board(company)
    if linked:
        known = next((b for b in _registry() if (b.ats, b.board.lower()) == (linked[0], linked[1].lower())), None)
        return [known or Board(ats=linked[0], board=linked[1], name=linked[1])]
    wanted = _simple(company)
    if wanted in SITES:
        return [Board(ats=wanted, board=wanted, name=SITES[wanted])]
    if len(wanted) < 2:
        return []
    exact = [b for b in _registry() if wanted in (_simple(b.name), _simple(b.board))]
    return (exact or [b for b in _registry() if _simple(b.name).startswith(wanted)])[:5]


def starter_boards() -> list[Board]:
    names = {(b.ats, b.board): b for b in _registry()}
    companies = [names.get(key) or Board(ats=key[0], board=key[1], name=key[1]) for key in STARTER_BOARDS]
    return companies + [Board(ats=site, board=site, name=name) for site, name in SITES.items()]


def _when(value) -> Optional[datetime]:
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


def _read_opening(board: Board, job: dict) -> Opening:
    if board.ats == "greenhouse":
        fields = dict(title=job["title"], url=job["absolute_url"], location=(job.get("location") or {}).get("name"),
                      posted=_when(job.get("first_published")))
    elif board.ats == "lever":
        fields = dict(title=job["text"], url=job["hostedUrl"], location=(job.get("categories") or {}).get("location"),
                      posted=_when(job.get("createdAt")))
    else:
        places = [job.get("location"), *(s.get("location") for s in job.get("secondaryLocations") or [])]
        if job.get("isRemote"):
            places.append("Remote")
        fields = dict(title=job["title"], url=job["jobUrl"], location=", ".join(p for p in places if p),
                      posted=_when(job.get("publishedAt")))
    fields["location"] = fields["location"] or ""
    posted = fields["posted"]
    return Opening(company=board.name, is_new=bool(posted and datetime.now(timezone.utc) - posted < NEW_FOR), **fields)


def _read_board(client: httpx.Client, board: Board, keywords: list[str], locations: list[str]) -> Optional[list[Opening]]:
    """Returns None when the board could not be read."""
    try:
        if board.ats in SITES:
            return [Opening(**{**job, "company": job["company"] or "Company not shown"}, site=board.name)
                    for job in read_site(client, board.ats, keywords, locations)]
        resp = client.get(LIST_API[board.ats].format(board.board))
        resp.raise_for_status()
        data = resp.json()
        jobs = data if isinstance(data, list) else data["jobs"]
    except Exception as exc:
        logger.info("Could not read %s/%s: %s", board.ats, board.board, exc)
        return None
    openings = []
    for job in jobs:
        try:
            openings.append(_read_opening(board, job))
        except Exception:  # one odd posting must not hide the others
            continue
    return openings


def _has_phrase(phrase: str, text: str) -> bool:
    """True when every word of the phrase is a whole word in the text, in any order."""
    words = set(re.findall(r"[\w+#]+", text.lower()))
    return bool(phrase.strip()) and set(re.findall(r"[\w+#]+", phrase.lower())) <= words


# Boards use either name for these cities.
CITY_NAMES = [{"bengaluru", "bangalore"}, {"gurugram", "gurgaon"}, {"mumbai", "bombay"}, {"chennai", "madras"}]


def _in_place(opening: Opening, locations: list[str]) -> bool:
    where = f"{opening.location} India" if opening.site else opening.location
    wanted = {name for place in locations for name in [place, *next((c for c in CITY_NAMES if place.lower() in c), [])]}
    return any(_has_phrase(place, where) for place in wanted)


class SearchResult(BaseModel):
    openings: list[Opening]
    matched: int
    companies_read: int
    companies_failed: list[str]


def search_openings(
    boards: list[Board], keywords: list[str], locations: list[str], exclude: list[str],
    client: Optional[httpx.Client] = None,
) -> SearchResult:
    """Filters openings by title and place. The best matches come first, then the newest."""
    own_client = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT})
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda board: _read_board(client, board, keywords, locations), boards))
    finally:
        if own_client:
            client.close()

    ranked = []
    for opening in (o for found in results if found for o in found):
        hits = sum(_has_phrase(k, opening.title) for k in keywords)
        in_place = _in_place(opening, locations)
        if (keywords and not hits) or any(_has_phrase(x, opening.title) for x in exclude):
            continue
        if locations and opening.location and not in_place:
            continue
        posted = opening.posted.timestamp() if opening.posted else 0
        ranked.append(((hits, in_place, posted), opening))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return SearchResult(
        openings=[opening for _, opening in ranked[:MAX_RESULTS]], matched=len(ranked),
        companies_read=sum(found is not None for found in results),
        companies_failed=[b.name for b, found in zip(boards, results) if found is None],
    )
