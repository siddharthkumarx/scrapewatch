"""Polite access: the user agent, robots.txt for every URL and the per-host pace."""

from __future__ import annotations

import asyncio
import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

REPO_URL = "https://github.com/siddharthkumarx/scrapewatch"
AGENT_TOKEN = "scrapewatch-battle"  # noqa: S105 (the robots.txt agent name)
USER_AGENT = f"{AGENT_TOKEN}/0.1 (+{REPO_URL})"
MIN_INTERVAL_S = 2.0  # at most one request every 2 seconds per host
MAX_PAGE_READS_PER_SITE = (
    8  # httpx and browser reads together, per site and run (6 until 2026-12-09)
)
MAX_PAGES_PER_SITE = MAX_PAGE_READS_PER_SITE // 2  # each page is read twice
TIMEOUT_S = 20.0

# Never read, whatever a list says (the hard rules in docs/battle.md): large marketplaces,
# search engines and social networks. A host is refused when any of its labels is one of these.
FORBIDDEN_NAMES = frozenset(
    {
        "amazon",
        "walmart",
        "ebay",
        "google",
        "linkedin",
        "facebook",
        "instagram",
        "twitter",
        "tiktok",
        "reddit",
        "pinterest",
        "tumblr",
        "snapchat",
        "threads",
        "youtube",
        "mastodon",
        "bsky",
        "etsy",
        "indeed",
        "glassdoor",
        "zillow",
    }
)


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def forbidden_host(host: str) -> bool:
    """True for marketplaces, search engines and social networks the battle never reads."""
    h = host.lower().strip(".")
    if h == "x.com" or h.endswith(".x.com"):
        return True
    return any(label in FORBIDDEN_NAMES for label in h.split("."))


@dataclass
class HostPace:
    """One request every ``interval`` seconds per host, across every task of a process.

    ``share(host, key)`` paces a host together with every other host under the same key: the
    stores of one hosted platform answer from one shared edge, which limits a client across
    all of them (the first run met 429s on Shopify stores read in parallel, each host paced
    on its own). Shared hosts then get one request every ``interval`` seconds between them.
    """

    interval: float = MIN_INTERVAL_S
    _last: dict[str, float] = field(default_factory=dict)
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict)
    _shared: dict[str, str] = field(default_factory=dict)
    _key_interval: dict[str, float] = field(default_factory=dict)
    _host_last: dict[str, float] = field(default_factory=dict)

    def share(self, host: str, key: str, interval: float | None = None) -> None:
        """Pace ``host`` with every host under ``key``; ``interval`` (never below the
        per-host one) sets the gap between requests to the shared edge."""
        self._shared[host] = key
        if interval is not None:
            self._key_interval[key] = interval

    def key(self, host: str) -> str:
        return self._shared.get(host, host)

    def lock(self, host: str) -> asyncio.Lock:
        k = self.key(host)
        if k not in self._locks:
            self._locks[k] = asyncio.Lock()
        return self._locks[k]

    async def wait(self, host: str) -> None:
        """Sleep until the host may be asked again; call with ``lock(host)`` held.

        A shared edge with a shorter gap still keeps each of its hosts to one request every
        ``interval`` seconds.
        """
        own = self._host_last.get(host)
        if own is not None and self.key(host) != host:
            delay = own + self.interval - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
        key = self.key(host)
        last = self._last.get(key)
        if last is not None:
            delay = last + self._key_interval.get(key, self.interval) - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)

    def done(self, host: str) -> None:
        """Mark the end of a request (the next one starts ``interval`` after this)."""
        now = time.monotonic()
        self._last[self.key(host)] = now
        self._host_last[host] = now


@dataclass
class RobotsAnswer:
    allowed: bool
    source: str  # "robots.txt" | "no robots.txt (404)" | "robots.txt http 503" | ...


class Robots:
    """robots.txt per host, fetched once per run, read for the ``scrapewatch-battle`` token.

    RFC 9309: a 4xx answer means no rules (everything allowed); a 5xx answer or no answer
    means nothing is allowed. 401 and 403 are read as "nothing allowed" too.
    """

    def __init__(self, client: httpx.AsyncClient, pace: HostPace) -> None:
        self.client = client
        self.pace = pace
        self._parsers: dict[str, tuple[urllib.robotparser.RobotFileParser | None, str]] = {}
        self.requests = 0

    async def _load(
        self, scheme: str, host: str
    ) -> tuple[urllib.robotparser.RobotFileParser | None, str]:
        url = f"{scheme}://{host}/robots.txt"
        async with self.pace.lock(host):
            await self.pace.wait(host)
            try:
                self.requests += 1
                r = await self.client.get(url, follow_redirects=True)
                status = r.status_code
                text = r.text if status < 300 else ""
            except httpx.HTTPError as exc:
                return None, f"robots.txt unreachable ({type(exc).__name__})"
            finally:
                self.pace.done(host)
        parser = urllib.robotparser.RobotFileParser()
        if status in (401, 403):
            return None, f"robots.txt http {status}"
        if 400 <= status < 500:
            parser.parse([])
            return parser, f"no robots.txt ({status})"
        if status >= 300:
            return None, f"robots.txt http {status}"
        parser.parse(text.splitlines())
        return parser, "robots.txt"

    async def check(self, url: str) -> RobotsAnswer:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if host not in self._parsers:
            self._parsers[host] = await self._load(parts.scheme or "https", host)
        parser, source = self._parsers[host]
        if parser is None:
            return RobotsAnswer(False, source)
        return RobotsAnswer(parser.can_fetch(AGENT_TOKEN, url), source)


def new_client(timeout: float = TIMEOUT_S) -> httpx.AsyncClient:
    """A plain httpx client: the project's user agent, nothing else changed."""
    return httpx.AsyncClient(
        headers={"user-agent": USER_AGENT},
        timeout=timeout,
        follow_redirects=True,
    )
