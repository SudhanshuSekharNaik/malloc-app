"""Opens links pasted by users without letting them reach private networks (SSRF)."""
import ipaddress
import socket
from urllib.parse import urljoin

import httpx

MAX_REDIRECTS = 5
NAT64 = ipaddress.ip_network("64:ff9b::/96")  # can wrap a private IPv4 address


def _public_address(url: httpx.URL) -> str:
    """Resolves the host and returns an address, provided every one is public."""
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("Only http(s) links are supported")
    port = url.port or (443 if url.scheme == "https" else 80)
    found = socket.getaddrinfo(url.host, port, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(info[4][0]) for info in found]
    for address in addresses:
        if not address.is_global or address.is_multicast or (address.version == 6 and address in NAT64):
            raise ValueError("Link points to a private network address")
    if not addresses:
        raise ValueError("Link has no address")
    return str(min(addresses, key=lambda a: a.version))  # IPv4 first: many hosts lack IPv6


def fetch_public_page(client: httpx.Client, link: str) -> httpx.Response:
    """
    GETs a page, checking every redirect. It connects to the exact address that
    was checked, so the name cannot point somewhere else a moment later.
    """
    for _ in range(MAX_REDIRECTS + 1):
        url = httpx.URL(link)
        resp = client.get(
            url.copy_with(host=_public_address(url)),
            headers={"Host": url.netloc.decode()},
            extensions={"sni_hostname": url.host},
            follow_redirects=False,
        )
        if not resp.has_redirect_location:
            return resp
        link = urljoin(link, resp.headers["location"])
    raise ValueError("Too many redirects")
