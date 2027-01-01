"""
Reads a few public pages of a company's own website and the email addresses on them.

It follows robots.txt and keeps only addresses the company wrote out in plain
sight. Addresses that a site hides from programs stay hidden, and none are guessed.
"""
import json
import logging
import re
import time
from typing import Iterator, Literal, Optional
from urllib.parse import unquote, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import dns.exception
import dns.resolver
import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel

from app.services.job_sites import USER_AGENT
from app.services.liveness import resolve_board
from app.services.safe_fetch import fetch_public_page
from app.services.scraper import clean_text

logger = logging.getLogger("memora.company_site")

MAX_PAGES = 8
PAGE_CHARS = 3000
PAUSE = 0.3
KEEP_FOR = 3600  # seconds
EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9][\w.+-]{0,63}@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,24}(?![\w-])")
# The pages that matter, best first, with how many of each to read.
PAGE_KINDS = [("contact", r"contact|reach-us|get-in-touch", 1), ("careers", r"career|jobs?\b|join|hiring|work-with-us", 2),
              ("about", r"about|company|who-we-are|our-story", 2), ("team", r"team|people|leadership|founders?", 1), ("blog", r"blog|engineering|news", 1)]
COMMON_PATHS = {"contact": "/contact", "careers": "/careers", "about": "/about"}
NOT_COMPANY_SITES = re.compile(r"(?:^|\.)(?:linkedin|facebook|instagram|twitter|x|youtube|google|naukri|indeed|internshala|instahyre|glassdoor|"
                               r"wellfound|greenhouse|lever|ashbyhq|myworkdayjobs|github|medium|wikipedia)\.(?:com|co|io|org|in)$")
CAREERS_BOX = re.compile(r"^(?:careers?|jobs?|hr|hiring|talent|recruit\w*|people|work|join|resumes?|cv|internships?)(?:[._-]|$)", re.IGNORECASE)
GENERAL_BOX = re.compile(r"^(?:hello|hi|hey|info|contact|team|office|admin|enquir\w*|inquir\w*|mail|connect)(?:[._-]|$)", re.IGNORECASE)
WRONG_BOX = re.compile(r"no-?reply|do-?not-?reply|privacy|legal|security|abuse|press|media|billing|invoice|account|support|help|sales|grievance|"
                       r"compliance|dpo|webmaster|unsubscribe|investor|example|your-?name|user@|sentry", re.IGNORECASE)


class SiteError(ValueError):
    """A problem to explain to the user."""


class Email(BaseModel):
    address: str
    kind: Literal["careers", "person", "general"]
    source: str  # the page it was found on
    own_domain: bool


class Page(BaseModel):
    url: str
    kind: str
    text: str


class Site(BaseModel):
    domain: str
    url: str
    pages: list[Page]
    emails: list[Email]
    careers_page: str = ""
    job_board: str = ""  # a link to the company's Greenhouse, Lever, Ashby or Workday board


def base_domain(host: str) -> str:
    """"careers.acme.co.in" becomes "acme.co.in"."""
    parts = host.lower().split(":")[0].strip(".").split(".")
    size = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "ac", "gov", "edu") else 2
    return ".".join(parts[-size:])


def company_address(text: str) -> str:
    """Turns what the user typed into the home page to start from."""
    text = text.strip()
    url = urlparse(text if "//" in text else f"https://{text}")
    host = (url.hostname or "").lower()
    if url.scheme not in ("http", "https") or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,24}", host):
        raise SiteError("Enter the company's website, such as acme.com. A name alone is not enough to find the right company.")
    if NOT_COMPANY_SITES.search(host) or resolve_board(text):
        raise SiteError("That is a job site or social network. Enter the company's own website.")
    return f"{url.scheme}://{host}"


def _robots(client: httpx.Client, home: str) -> RobotFileParser:
    rules = RobotFileParser()
    rules.parse([])
    try:
        resp = fetch_public_page(client, f"{home}/robots.txt")
        if resp.status_code == 200:
            rules.parse(resp.text.splitlines())
    except (httpx.HTTPError, ValueError, OSError) as exc:
        logger.info("No robots.txt for %s: %s", home, exc)
    return rules


def _emails_in(soup: BeautifulSoup) -> Iterator[str]:
    for link in soup.select('a[href^="mailto:" i]'):
        yield from EMAIL.findall(unquote(link["href"][7:].split("?")[0]))
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    yield from EMAIL.findall(soup.get_text(" "))


def _email(address: str, source: str, domain: str) -> Optional[Email]:
    if WRONG_BOX.search(address) or re.search(r"\.(?:png|jpe?g|gif|svg|webp|css|js)$", address, re.IGNORECASE):
        return None
    name = address.split("@")[0]
    kind = "careers" if CAREERS_BOX.match(name) else "general" if GENERAL_BOX.match(name) else "person"
    return Email(address=address, kind=kind, source=source, own_domain=base_domain(address.split("@")[1]) == domain)


def _links(soup: BeautifulSoup, page_url: str, domain: str) -> tuple[dict[str, list[str]], str]:
    """Returns the company's own pages by kind, and its job board if it links to one."""
    found: dict[str, list[str]] = {}
    board = ""
    for link in soup.select("a[href]"):
        url = urljoin(page_url, link["href"]).split("#")[0]
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            continue
        if not board and resolve_board(url):
            board = url
        if base_domain(parsed.hostname or "") != domain or re.search(r"\.(?:pdf|zip|png|jpe?g|docx?)$", parsed.path, re.IGNORECASE):
            continue
        words = f"{parsed.hostname} {parsed.path} {link.get_text(' ', strip=True)[:40]}".lower()
        kind = next((kind for kind, pattern, _ in PAGE_KINDS if re.search(pattern, words)), None)
        if kind and url not in found.setdefault(kind, []):
            found[kind].append(url)
    for urls in found.values():
        urls.sort(key=len)  # "/careers" before "/careers/a-long-article"
    return found, board


def read_company_site(address: str, client: Optional[httpx.Client] = None) -> Site:
    """Raises SiteError when nothing useful could be read."""
    home = company_address(address)
    own_client = client is None
    client = client or httpx.Client(timeout=10, headers={"User-Agent": USER_AGENT})
    try:
        rules = _robots(client, home)
        if not rules.can_fetch(USER_AGENT, f"{home}/"):
            raise SiteError("This website asks programs not to read it, so malloc() won't. Look for a contact on the site yourself.")
        try:
            resp = fetch_public_page(client, home)
        except (httpx.HTTPError, ValueError, OSError) as exc:
            raise SiteError("That website could not be opened. Check the address.") from exc
        if resp.status_code != 200:
            raise SiteError(f"That website did not let malloc() read it (HTTP {resp.status_code}).")
        host = resp.request.headers["host"]  # where any redirect ended up
        home, domain = f"{resp.request.url.scheme}://{host}", base_domain(host)

        pages, emails, careers = [], {}, ""
        soup = BeautifulSoup(resp.text, "html.parser")
        links, board = _links(soup, f"{home}/", domain)
        queue = [(url, kind) for kind, _, limit in PAGE_KINDS for url in (links.get(kind) or [home + COMMON_PATHS[kind]] if kind in COMMON_PATHS
                                                                        else links.get(kind, []))[:limit]]
        queue = [item for item in queue if item[0].rstrip("/") != home][:MAX_PAGES - 1]

        def keep(url: str, kind: str, html: str) -> None:
            text = clean_text(html)
            if text:
                pages.append(Page(url=url, kind=kind, text=text[:PAGE_CHARS]))
            for address in _emails_in(BeautifulSoup(html, "html.parser")):
                email = _email(address, url, domain)
                if email:
                    emails.setdefault(address.lower(), email)

        keep(f"{home}/", "home", resp.text)
        for url, kind in queue:
            if not rules.can_fetch(USER_AGENT, url):
                continue
            time.sleep(PAUSE)
            try:
                page = fetch_public_page(client, url)
            except (httpx.HTTPError, ValueError, OSError):
                continue
            if page.status_code != 200 or "html" not in page.headers.get("content-type", "html"):
                continue
            keep(url, kind, page.text)
            if kind == "careers":
                careers = careers or url
                board = board or _links(BeautifulSoup(page.text, "html.parser"), url, domain)[1]
    finally:
        if own_client:
            client.close()

    if not emails and sum(len(page.text) for page in pages) < 200:
        raise SiteError("The site opened, but there was almost no text to read. It may only work in a browser.")
    order = {"careers": 0, "person": 1, "general": 2}
    ranked = sorted(emails.values(), key=lambda e: (not e.own_domain, order[e.kind]))
    return Site(domain=domain, url=home, pages=pages, emails=ranked[:12], careers_page=careers, job_board=board)


_recent: dict[str, tuple[float, str]] = {}


def read_recent_site(address: str) -> Site:
    """Reuses a site read in the last hour, so writing a draft doesn't visit it again."""
    key = company_address(address)
    saved = _recent.get(key)
    if saved and time.monotonic() - saved[0] < KEEP_FOR:
        return Site.model_validate(json.loads(saved[1]))
    site = read_company_site(key)
    if len(_recent) >= 100:
        _recent.pop(next(iter(_recent)))
    _recent[key] = (time.monotonic(), site.model_dump_json())
    return site


def accepts_mail(domain: str) -> Optional[bool]:
    """Whether the domain has a mail server. None when that could not be checked. It does not prove that one mailbox exists."""
    try:
        servers = dns.resolver.resolve(domain, "MX", lifetime=4)
        return any(str(server.exchange) != "." for server in servers)  # "." means "we take no mail"
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return False
    except (dns.exception.DNSException, OSError):
        return None
