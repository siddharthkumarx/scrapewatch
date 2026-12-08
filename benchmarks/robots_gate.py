"""robots.txt gate for the benchmark scripts: every URL is checked before it is fetched.

Each host's robots.txt is read once (with the benchmark's user agent) and every check is kept,
so the results file can show that each path fetched was allowed. A URL that robots.txt
disallows is skipped, never fetched. A robots.txt that cannot be read (network error or a
5xx) counts as "disallow everything" for that host; a 4xx means no rules, as RFC 9309 says.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx


class RobotsGate:
    """Reads robots.txt per host and records every decision."""

    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent
        self._parsers: dict[str, RobotFileParser | None] = {}
        self.checks: list[dict[str, Any]] = []

    def _parser(self, origin: str) -> RobotFileParser | None:
        if origin not in self._parsers:
            parser: RobotFileParser | None = RobotFileParser()
            try:
                r = httpx.get(
                    f"{origin}/robots.txt",
                    headers={"user-agent": self.user_agent},
                    timeout=30,
                    follow_redirects=True,
                )
                if r.status_code >= 500:
                    parser = None
                elif r.status_code >= 400:
                    parser.parse([])  # no robots.txt: everything allowed
                else:
                    parser.parse(r.text.splitlines())
            except httpx.HTTPError:
                parser = None
            self._parsers[origin] = parser
        return self._parsers[origin]

    def allowed(self, url: str) -> bool:
        """True when robots.txt lets this user agent fetch ``url``; the answer is recorded."""
        parts = urlsplit(url)
        parser = self._parser(f"{parts.scheme}://{parts.netloc}")
        ok = parser is not None and parser.can_fetch(self.user_agent, url)
        self.checks.append(
            {"url": url, "allowed": ok, "robots_read": parser is not None},
        )
        if not ok:
            print(f"  robots.txt: skipped {url}", flush=True)
        return ok
