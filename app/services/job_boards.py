"""
Finds openings on company job boards.

Greenhouse, Lever, Ashby and Workday serve each company's openings as JSON, so a
search costs no AI tokens. Company names are matched in board_registry.
"""
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Literal, Optional, Union
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.services.board_registry import Board, known_board, registry
from app.services.job_sites import SITES, USER_AGENT, read_site
from app.services.liveness import resolve_board
from app.services.places import has_phrase, is_in
from app.services.workday import read_workday

logger = logging.getLogger("memora.job_boards")

LIST_API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
# Used until the user picks companies: teams that hire for AI and software in India.
STARTER_BOARDS = [
    ("ashby", "sarvam"), ("ashby", "atlan"), ("ashby", "composio"), ("ashby", "smallest"), ("ashby", "nanonets"),
    ("ashby", "spotdraft"), ("ashby", "tekion"), ("lever", "cred"), ("lever", "meesho"), ("lever", "mindtickle"), ("lever", "zeta"),
    ("lever", "hevodata"), ("greenhouse", "observeai"), ("greenhouse", "netradyne"), ("greenhouse", "groww"),
    ("greenhouse", "inmobi"), ("greenhouse", "databricks"), ("greenhouse", "razorpaysoftwareprivatelimited"), ("greenhouse", "druva"),
    ("greenhouse", "rubrik"), ("greenhouse", "gleanwork"),
    ("workday", "fractal/wd1/Careers"), ("workday", "quantiphi/wd1/Careers_at_Quantiphi"), ("workday", "uniphore/wd503/Uniphore"),
    ("workday", "postman/wd108/careers"), ("workday", "browserstack/wd3/External"),
    ("workday", "nvidia/wd5/NVIDIAExternalCareerSite"), ("workday", "adobe/wd5/external_experienced"),
    ("workday", "salesforce/wd12/External_Career_Site"), ("workday", "cisco/wd5/Cisco_Careers"), ("workday", "intel/wd1/External"),
    ("workday", "mastercard/wd1/CorporateCareers"), ("workday", "paypal/wd1/jobs"), ("workday", "walmart/wd504/WalmartExternal"),
    ("workday", "hpe/wd5/ACJobSite"), ("workday", "micron/wd1/External"), ("workday", "redhat/wd5/Jobs"),
]
NEW_FOR = timedelta(days=7)
MAX_RESULTS = 10
MAX_PER_COMPANY = 2  # so one large employer can't fill the whole list
SENIOR = re.compile(r"\b(?:senior|sr|snr|staff|principal|lead|leader|manager|mgr|director|head|architect|vp|president|chief|expert|distinguished|"
                    r"fellow|[lps]mts|ii|iii|iv|v)\b"
                    r"|\b(?:engineer|developer|scientist|analyst|sde|mts)[\s-]*[2-9]\b", re.IGNORECASE)
YEARS = re.compile(r"(\d+)\s*(?:\+|(?:-|–|to)\s*\d+\s*\+?)?\s*(?:yrs?|years?|yoe)\b", re.IGNORECASE)
EXPERIENCED = re.compile(r"\b(?:level|l|e|ic)[\s-]*[3-9]\b|\bmid[\s-]?level\b|\bexperienced\b", re.IGNORECASE)
FOR_FRESHERS = re.compile(r"\b(?:intern|internship(?!\s+program)|trainee|freshers?|apprentice)\b", re.IGNORECASE)
NEW_GRADUATES = re.compile(r"\bnew grad(?:uate)?\b|\bgraduate (?:engineer|developer|analyst|program)|^associate product manager\b", re.IGNORECASE)
CLEARLY_SENIOR = re.compile(r"\b(?:senior|sr|head|director|principal|vp)\b", re.IGNORECASE)
EARLY = re.compile(r"\b(?:intern|internship|graduate|grad|trainee|junior|jr|fresher|freshers|apprentice|entry|associate|early career|campus|i)\b", re.IGNORECASE)


class Opening(BaseModel):
    company: str
    title: str
    location: str = ""
    url: str
    posted: Optional[datetime] = None
    is_new: bool = False
    site: str = ""  # set for job sites that list many companies
    earlier_verdict: str = ""  # set when the user already checked this job
    place_confirmed: bool = Field(False, exclude=True)  # the board filtered by place, though the text may only say "3 Locations"


def _simple(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_boards(company: str) -> list[Board]:
    """Matches a job board link or a company name. Exact names come first."""
    linked = resolve_board(company)
    if linked:
        return [known_board(*linked)]
    wanted = _simple(company)
    if wanted in SITES:
        return [Board(ats=wanted, board=wanted, name=SITES[wanted])]
    if len(wanted) < 2:
        return []
    exact = [b for b in registry().values() if wanted in (_simple(b.name), _simple(b.board))]
    return (exact or [b for b in registry().values() if _simple(b.name).startswith(wanted)])[:5]


def starter_boards() -> list[Board]:
    companies = [known_board(*key) for key in STARTER_BOARDS]
    return companies + [Board(ats=site, board=site, name=name) for site, name in SITES.items()]


def _when(value) -> Optional[datetime]:
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


def _is_new(posted: Optional[datetime]) -> bool:
    return bool(posted and datetime.now(timezone.utc) - posted < NEW_FOR)


def _read_opening(board: Board, job: dict) -> Opening:
    if board.ats == "greenhouse":
        url = job["absolute_url"]
        if not (urlparse(url).hostname or "").endswith("greenhouse.io") and job.get("id"):
            # A company's own page often loads the job with a script, so its text cannot be read there.
            url = f"https://job-boards.greenhouse.io/{board.board}/jobs/{job['id']}"
        fields = dict(title=job["title"], url=url, location=(job.get("location") or {}).get("name"),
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
    return Opening(company=board.name, is_new=_is_new(fields["posted"]), **fields)


def _read_board(client: httpx.Client, board: Board, keywords: list[str], locations: list[str], pages: int = 1) -> Union[list[Opening], Exception]:
    """Returns the problem when the board could not be read."""
    try:
        if board.ats in SITES:
            return [Opening(**{**job, "company": job["company"] or "Company not shown"}, site=board.name)
                    for job in read_site(client, board.ats, keywords, locations)]
        if board.ats == "workday":
            return [Opening(company=board.name, is_new=_is_new(job["posted"]), **job)
                    for job in read_workday(client, board.board, keywords, locations, pages)]
        resp = client.get(LIST_API[board.ats].format(board.board))
        resp.raise_for_status()
        data = resp.json()
        jobs = data if isinstance(data, list) else data["jobs"]
    except Exception as exc:
        logger.info("Could not read %s/%s: %s", board.ats, board.board, exc)
        return exc
    openings = []
    for job in jobs:
        try:
            openings.append(_read_opening(board, job))
        except Exception:  # one odd posting must not hide the others
            continue
    return openings


def _in_place(opening: Opening, locations: list[str]) -> bool:
    return is_in(f"{opening.location} India" if opening.site else opening.location, locations)


class SearchResult(BaseModel):
    openings: list[Opening]
    matched: int
    companies_read: int
    companies_failed: list[str]


def _new_client() -> httpx.Client:
    """Keeps no cookies: one company's cookies can make another company's site refuse a request."""
    no_cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
    return httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, cookies=no_cookies)


def _for_experienced(title: str) -> bool:
    if FOR_FRESHERS.search(title):  # "Product Manager Intern" is an early role
        return False
    years = YEARS.search(title)
    if NEW_GRADUATES.search(title) and not CLEARLY_SENIOR.search(title) and not (years and int(years[1]) >= 3):
        return False
    return bool(SENIOR.search(title) or EXPERIENCED.search(title)) or bool(years and int(years[1]) >= 2)


def _shortlist(openings: list[Opening], limit: int) -> list[Opening]:
    """The best few from each company first, then the rest in order."""
    first, rest, seen = [], [], {}
    for opening in openings:
        seen[opening.company] = seen.get(opening.company, 0) + 1
        (first if seen[opening.company] <= MAX_PER_COMPANY else rest).append(opening)
    return (first + rest)[:limit]


def search_openings(
    boards: list[Board], keywords: list[str], locations: list[str], exclude: list[str],
    client: Optional[httpx.Client] = None, level: Literal["fresher", "any"] = "any", limit: int = MAX_RESULTS,
) -> SearchResult:
    """Filters openings by title, place and level. The best matches come first, then the newest."""
    own_client = client is None
    client = client or _new_client()
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda board: _read_board(client, board, keywords, locations, 2 if level == "fresher" else 1), boards))
    finally:
        if own_client:
            client.close()

    ranked = []
    for opening in (o for found in results if isinstance(found, list) for o in found):
        hits = sum(has_phrase(k, opening.title) for k in keywords)
        in_place = opening.place_confirmed or _in_place(opening, locations)
        if (keywords and not hits) or any(has_phrase(x, opening.title) for x in exclude):
            continue
        if level == "fresher" and _for_experienced(opening.title):
            continue
        if locations and opening.location and not in_place:
            continue
        posted = opening.posted.timestamp() if opening.posted else 0
        early = level == "fresher" and bool(EARLY.search(opening.title))
        ranked.append(((hits, early, in_place, posted), opening))
    ranked.sort(key=lambda item: item[0], reverse=True)
    unique = {}  # large companies often post the same job twice
    for _, opening in ranked:
        unique.setdefault((opening.company, opening.title.lower(), opening.location), opening)
    return SearchResult(
        openings=_shortlist(list(unique.values()), limit), matched=len(unique),
        companies_read=sum(isinstance(found, list) for found in results),
        companies_failed=[b.name for b, found in zip(boards, results) if not isinstance(found, list)],
    )
