"""
Is this job posting still open?

Greenhouse, Lever, Ashby and Workday expose public JSON APIs, so those are asked
directly. Any other link is fetched as a page and read for a 404/410, an
expired JobPosting date, or a closure notice.

Rule: calling a live job "closed" costs the user a real opportunity, so
"closed" needs explicit proof. Anything ambiguous is "unconfirmed".

Approach inspired by career-ops (MIT, github.com/career-ops-hq/career-ops).
"""
import html
import logging
import re
from datetime import date, datetime, timezone
from typing import Literal, Optional
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from pydantic import BaseModel

from app.services.board_registry import known_board, registry
from app.services.safe_fetch import fetch_public_page
from app.services.scraper import USER_AGENT, clean_text, find_job_posting_data, parse_job_html
from app.services.workday import read_link

logger = logging.getLogger("memora.liveness")

TIMEOUT = 12.0
SAFE_SEGMENT = re.compile(r"[A-Za-z0-9._ -]+")

# A notice stands at the start of a sentence. Mid-sentence, the same words often
# describe an open job: "reviewed on a rolling basis until the position has been filled".
CLOSED_NOTICE = re.compile(
    r"(?:^|[.!?\n]\s*)"
    r"(?P<notice>(?:(?:Sorry|Unfortunately),?\s+(?:this|the)|This|The|THIS|THE)\s+"
    r"(?i:(?:job|position|role|posting|listing|vacancy|opening)(?:\s+(?:posting|listing))?\s+"
    r"(?:is\s+no\s+longer\s+(?:available|open|active|accepting\s+applications)"
    r"|has\s+(?:expired|closed|been\s+(?:filled|closed|removed))"
    r"|is\s+(?:now\s+)?closed))(?=\s*(?:[.!\n]|$))"
    r"|(?:No|NO)\s+(?i:longer\s+accepting\s+applications)(?=\s*[.!]?\s*(?:\n|$)))"
)


class Liveness(BaseModel):
    status: Literal["active", "closed", "unconfirmed"]
    evidence: str
    source: str
    company: str = ""
    role_title: str = ""
    description: str = ""


def _segments(url) -> Optional[list[str]]:
    parts = [unquote(p) for p in url.path.split("/") if p]
    if all(SAFE_SEGMENT.fullmatch(p) and ".." not in p for p in parts):
        return parts
    return None


def resolve_board(url: str) -> Optional[tuple[str, str]]:
    """Reads the job board and company from any Greenhouse, Lever, Ashby or Workday link."""
    workday = read_link(url)
    if workday:
        return "workday", workday["board"]
    parsed = urlparse(url.strip() if "//" in url else f"https://{url.strip()}")
    parts = _segments(parsed)
    host = (parsed.hostname or "").lower()
    if not parts:
        return None
    if re.fullmatch(r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io", host):
        return "greenhouse", parts[0]
    return {"jobs.lever.co": ("lever", parts[0]), "jobs.ashbyhq.com": ("ashby", parts[0])}.get(host)


def _greenhouse_id(url: str) -> str:
    """The job number in a link to a company's own site, such as company.com/careers?gh_jid=123."""
    number = parse_qs(urlparse(url).query).get("gh_jid", [""])[0]
    return number if number.isdigit() else ""


def _greenhouse_on_own_site(url: str) -> Optional[dict]:
    """Guesses the company's board from its web address. The answer is used only if it points back to that address."""
    number, host = _greenhouse_id(url), (urlparse(url).hostname or "").lower()
    for name in reversed(host.split(".")[:-1]) if number else ():
        if ("greenhouse", name) in registry():
            return {"board": "greenhouse", "org": name, "id": number, "own_site": host.removeprefix("www."),
                    "api": f"https://boards-api.greenhouse.io/v1/boards/{name}/jobs/{number}"}
    return None


def resolve_board_api(url: str) -> Optional[dict]:
    """Maps a posting URL to a fixed-host public API URL, or None if unsupported."""
    workday = read_link(url)
    if workday and workday["job"]:
        return {"board": "workday", "org": workday["board"], "id": workday["job"], "api": workday["api"]}
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = _segments(parsed)
    if not parts:
        return None

    if re.fullmatch(r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io", host):
        if len(parts) == 3 and parts[1] == "jobs" and parts[2].isdigit():
            return {"board": "greenhouse", "org": parts[0], "id": parts[2],
                    "api": f"https://boards-api.greenhouse.io/v1/boards/{parts[0]}/jobs/{parts[2]}"}
    elif host in ("jobs.lever.co", "jobs.eu.lever.co"):
        if len(parts) >= 2 and parts[1] != "apply":
            return {"board": "lever", "org": parts[0], "id": parts[1],
                    "api": f"https://{host.replace('jobs.', 'api.', 1)}/v0/postings/{parts[0]}/{parts[1]}"}
    elif host == "jobs.ashbyhq.com":
        if len(parts) >= 2:
            return {"board": "ashby", "org": parts[0], "id": parts[1],
                    "api": f"https://api.ashbyhq.com/posting-api/job-board/{parts[0]}"}
    return _greenhouse_on_own_site(url)


def _workday_removed(resp: httpx.Response) -> bool:
    """A missing job is a 404. A withdrawn one is a 403 with this code; any other 403 may just be a block."""
    if resp.status_code == 403:
        try:
            return resp.json().get("errorCode") == "S22"
        except (ValueError, AttributeError):
            return False
    return resp.status_code in (404, 410)


def _workday_text(job: dict) -> str:
    """Puts the place and job type first, because the description often leaves them out."""
    places = ", ".join(p for p in [job.get("location"), *(job.get("additionalLocations") or [])] if p)
    facts = [f"Location: {places}" if places else "", f"Type: {job['timeType']}" if job.get("timeType") else ""]
    return "\n".join([*filter(None, facts), clean_text(job.get("jobDescription") or "")])


def _check_board(client: httpx.Client, target: dict) -> Optional[Liveness]:
    """Returns None when the API is inconclusive and the page should be read instead."""
    board, org = target["board"], target["org"]
    source = f"{board.title()} job board"
    resp = client.get(target["api"])
    if target.get("own_site") and (resp.status_code != 200 or target["own_site"] not in str(resp.json().get("absolute_url"))):
        return None  # the guessed board was another company's

    # Only Greenhouse's 404 proves removal: Lever hides some live postings from
    # its API, and an Ashby 404 is about the whole board, not this posting.
    if resp.status_code in (404, 410) and board == "greenhouse":
        return Liveness(status="closed", source=source,
                        evidence=f"The company's Greenhouse board no longer has this job (HTTP {resp.status_code}).")
    if board == "workday" and _workday_removed(resp):
        return Liveness(status="closed", source=source, evidence="The company's career site no longer has this job.")
    if resp.status_code != 200:
        return None

    data = resp.json()
    if board == "workday":
        job = data["jobPostingInfo"]
        return Liveness(status="active", source=source, company=known_board("workday", org).name, role_title=job.get("title") or "",
                        description=_workday_text(job)[:10000], evidence="Listed on the company's career site right now.")
    if board == "greenhouse":
        title = data.get("title", "")
        text = clean_text(html.unescape(data.get("content") or ""))
    elif board == "lever":
        title = data.get("text", "")
        sections = [data.get("descriptionPlain") or ""]
        for block in data.get("lists") or []:
            sections.append(f"{block.get('text', '')}\n{clean_text(block.get('content') or '')}")
        sections.append(data.get("additionalPlain") or "")
        text = "\n\n".join(s.strip() for s in sections if s.strip())
    else:
        job = next((j for j in data.get("jobs") or [] if str(j.get("id")).lower() == target["id"].lower()), None)
        if job is None:  # could be unlisted rather than closed
            return None
        title = job.get("title", "")
        text = job.get("descriptionPlain") or clean_text(job.get("descriptionHtml") or "")

    return Liveness(status="active", source=source, company=data.get("company_name") or org,
                    role_title=title, description=text[:10000],
                    evidence=f"Listed on the company's {board.title()} board right now.")


APPLY_BY = re.compile(r"^Apply By\n(\d{1,2} [A-Za-z]{3})' ?(\d{2})$", re.MULTILINE)


def _valid_through(page: str, description: str) -> Optional[date]:
    shown = APPLY_BY.search(description)  # Internshala
    if shown:
        try:
            return datetime.strptime(f"{shown[1]} {shown[2]}", "%d %b %y").date()
        except ValueError:
            pass
    posting = find_job_posting_data(page) or {}
    try:
        return date.fromisoformat(str(posting.get("validThrough", ""))[:10])
    except ValueError:
        return None


def _check_page(client: httpx.Client, url: str) -> Liveness:
    resp = fetch_public_page(client, url)
    if resp.status_code in (404, 410):
        return Liveness(status="closed", source="job page", evidence=f"The job page is gone (HTTP {resp.status_code}).")
    if resp.status_code != 200:
        return Liveness(status="unconfirmed", source="job page",
                        evidence=f"The site did not let us read the page (HTTP {resp.status_code}).")

    page = resp.text
    if _greenhouse_id(url) and not find_job_posting_data(page):
        # The job is added by a script, so this text would be the company's general careers page.
        return Liveness(status="unconfirmed", source="job page", evidence="This page loads its job with a script that we cannot run.")
    job = parse_job_html(url, page)
    details = dict(source="job page", company=job.company, role_title=job.role_title,
                   description=job.description)

    notice = CLOSED_NOTICE.search(clean_text(page))
    if notice:
        return Liveness(status="closed", evidence=f'The page says: "{" ".join(notice["notice"].split())}"', **details)

    expires = _valid_through(page, job.description)
    if expires and expires < datetime.now(timezone.utc).date():
        return Liveness(status="closed", evidence=f"The posting expired on {expires.isoformat()}.", **details)
    if expires:
        return Liveness(status="active", evidence=f"The posting is valid until {expires.isoformat()}.", **details)
    return Liveness(status="unconfirmed", evidence="The page loads, but nothing on it proves the job is still open.",
                    **details)


def check_liveness(url: str, client: Optional[httpx.Client] = None) -> Liveness:
    """Never raises: network trouble is reported as 'unconfirmed'."""
    own_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    try:
        target = resolve_board_api(url)
        if target:
            try:
                result = _check_board(client, target)
                if result:
                    return result
            except Exception as exc:  # unexpected data: the page can still answer
                logger.info("Board API check failed for %s: %s", url, exc)
        return _check_page(client, url)
    except Exception as exc:  # the web is messy, and a broken page proves nothing
        logger.info("Liveness check failed for %s: %s", url, exc)
        return Liveness(status="unconfirmed", source="job page",
                        evidence="We could not open this link. Check it yourself before applying.")
    finally:
        if own_client:
            client.close()
