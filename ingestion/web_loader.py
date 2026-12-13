"""Polite, robots.txt-aware fetching of public web pages.

Every request goes through :class:`PoliteFetcher`, which

* only speaks http/https and refuses hosts that resolve to private or loopback
  addresses (so a public API cannot be used to probe an internal network),
* honours ``robots.txt`` (including ``Crawl-delay``) before each page,
* waits between requests to the same host,
* caps response size and accepts HTML only.
"""

from __future__ import annotations

import ipaddress
import logging
import socket
import threading
import time
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)

USER_AGENT = "MarketAI-LeadBot/0.1 (+https://github.com/shobhit75/market_ai)"
MAX_BYTES = 1_500_000
MAX_REDIRECTS = 3
HTML_TYPES = ("text/html", "application/xhtml+xml")


class FetchError(RuntimeError):
    """Raised when a page must not be, or could not be, fetched."""


def is_public_host(host: str) -> bool:
    """Return True only if every address the host resolves to is publicly routable."""
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        try:
            if not ipaddress.ip_address(info[4][0]).is_global:
                return False
        except ValueError:
            return False
    return True


class PoliteFetcher:
    def __init__(
        self,
        delay_seconds: float = 2.0,
        timeout: float = 10.0,
        user_agent: str = USER_AGENT,
        session: requests.Session | None = None,
    ) -> None:
        self.delay_seconds = max(0.0, delay_seconds)
        self.timeout = timeout
        self.user_agent = user_agent
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept": "text/html"})
        self._robots: dict[str, robotparser.RobotFileParser] = {}
        self._last_hit: dict[str, float] = {}
        self._lock = threading.Lock()

    # -- robots.txt ---------------------------------------------------------------------------
    def _robots_for(self, origin: str) -> robotparser.RobotFileParser:
        with self._lock:
            cached = self._robots.get(origin)
        if cached is not None:
            return cached
        parser = robotparser.RobotFileParser()
        try:
            response = self.session.get(
                f"{origin}/robots.txt", timeout=self.timeout, allow_redirects=False
            )
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            elif 400 <= response.status_code < 500:
                parser.parse([])  # no robots file: everything is allowed (RFC 9309)
            else:
                parser.parse(["User-agent: *", "Disallow: /"])
        except requests.RequestException:
            parser.parse(["User-agent: *", "Disallow: /"])  # unreachable: stay away
        with self._lock:
            self._robots[origin] = parser
        return parser

    def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        return self._robots_for(origin).can_fetch(self.user_agent, url)

    def _wait_turn(self, origin: str) -> None:
        crawl_delay = self._robots_for(origin).crawl_delay(self.user_agent)
        delay = max(self.delay_seconds, float(crawl_delay or 0))
        with self._lock:
            last = self._last_hit.get(origin, 0.0)
            now = time.monotonic()
            wait = max(0.0, last + delay - now)
            self._last_hit[origin] = now + wait
        if wait:
            time.sleep(wait)

    # -- fetching -----------------------------------------------------------------------------
    def get(self, url: str) -> str:
        """Fetch one HTML page, or raise :class:`FetchError` with the reason."""
        for _ in range(MAX_REDIRECTS + 1):
            parts = urlparse(url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise FetchError(f"Unsupported URL: {url}")
            if not is_public_host(parts.hostname):
                raise FetchError(f"Refusing non-public host: {parts.hostname}")
            if not self.allowed(url):
                raise FetchError(f"robots.txt disallows fetching {url}")
            self._wait_turn(f"{parts.scheme}://{parts.netloc}")
            try:
                response = self.session.get(
                    url, timeout=self.timeout, allow_redirects=False, stream=True
                )
            except requests.RequestException as exc:
                raise FetchError(f"Request failed for {url}: {exc}") from exc
            try:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise FetchError(f"Redirect without Location from {url}")
                    url = urljoin(url, location)
                    continue
                if response.status_code != 200:
                    raise FetchError(f"HTTP {response.status_code} for {url}")
                content_type = response.headers.get("Content-Type", "").lower()
                if not any(kind in content_type for kind in HTML_TYPES):
                    raise FetchError(f"Not an HTML page: {url}")
                body = bytearray()
                for chunk in response.iter_content(chunk_size=16384):
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        break
                return bytes(body[:MAX_BYTES]).decode(
                    response.encoding or "utf-8", errors="replace"
                )
            finally:
                response.close()
        raise FetchError(f"Too many redirects for {url}")


__all__ = ["FetchError", "PoliteFetcher", "USER_AGENT", "is_public_host"]
