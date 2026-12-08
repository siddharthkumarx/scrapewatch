"""The truth label of a page, from two independent reads (docs/battle.md, "Truth table").

Read H is scrapewatch's own path (plain httpx); read B is a plain Playwright browser load. The
truth never looks at scrapewatch's label: only statuses, final URLs, visible text and item
counts that the battle measures itself. A pair the table cannot decide goes to the review
queue, where a person labels it (battle/labels.yaml).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# What a page truly was, in the guard's vocabulary plus two of the battle's own:
# not_found (an honest 404 or 410: the status says it) and unreachable (no answer to either
# read; not scored).
TRUTH_LABELS = (
    "ok",
    "not_found",
    "empty",
    "error_page",
    "challenge",
    "block",
    "captcha",
    "rate_limit",
    "login",
    "consent",
    "redirect",
    "unreachable",
)
# The guard labels that count as right for each truth label. The refused family (block,
# challenge, captcha, rate_limit) tells a scraper the same thing: no data, stop; a label from
# that family on a refused page is a catch. The confusion matrix keeps the exact labels.
REFUSED = frozenset({"block", "challenge", "captcha", "rate_limit"})
ACCEPTED: dict[str, frozenset[str]] = {
    "ok": frozenset({"ok"}),
    "not_found": frozenset({"ok", "error_page", "empty"}),
    "empty": frozenset({"empty", "error_page"}),
    "error_page": frozenset({"error_page", "empty"}),
    "challenge": REFUSED,
    "block": REFUSED,
    "captcha": REFUSED,
    "rate_limit": REFUSED,
    "login": frozenset({"login", "redirect"}),
    "consent": frozenset({"consent", "redirect"}),
    "redirect": frozenset({"redirect", "login", "consent"}),
}
# Truth labels that are problems a scraper must be told about (the catch rate's base).
PROBLEMS = frozenset(
    {
        "empty",
        "error_page",
        "challenge",
        "block",
        "captcha",
        "rate_limit",
        "login",
        "consent",
        "redirect",
    }
)
# Truth labels of pages that were fine (the false-alarm rate's base).
FINE = frozenset({"ok", "not_found"})

REFUSED_STATUS = frozenset({401, 403, 405, 407, 429, 451, 503})
CONTENT_TEXT = 200  # visible characters a page with content has at least
RICH_TEXT = 1000  # enough text to call a page content without the browser's word
SHORT_TEXT = 100  # a short page both reads agree on
LOGIN_PATH = re.compile(
    r"/(?:login|log-in|signin|sign-in|sign_in|account/login|session/new)\b", re.I
)


@dataclass(frozen=True)
class Read:
    """What one read measured (never the body)."""

    status: int | None  # None: no answer (timeout, DNS, TLS, reset)
    final_url: str | None = None
    text_length: int = 0  # visible characters
    items: int = 0  # items, leaving out those the home page also shows
    title: str | None = None

    @property
    def answered(self) -> bool:
        return self.status is not None

    @property
    def success(self) -> bool:
        return self.status is not None and 200 <= self.status < 300

    def content(self, role: str) -> bool:
        if not self.success or self.text_length < CONTENT_TEXT:
            return False
        return role == "home" or self.items >= 1

    @property
    def refused(self) -> bool:
        return self.status in REFUSED_STATUS

    @property
    def to_login(self) -> bool:
        return bool(self.final_url and LOGIN_PATH.search(self.final_url))


def decide(
    role: str, h: Read, b: Read, *, missing: bool = False, listing_items: int = 0
) -> tuple[str | None, str]:
    """``(truth label, rule)``; the label is None when the pair cannot decide (review).

    ``role`` is home, listing or past_end; ``missing`` marks a past_end page that is a path
    that does not exist (sites without pagination); ``listing_items`` is the item count of
    the listing page in the same run (an empty page needs a listing that had items).
    """
    if not h.answered and not b.answered:
        return "unreachable", "neither read got an answer"
    if h.status == 429:
        return "rate_limit", "httpx got 429"
    if h.status == 401:
        return "login", "httpx got 401"
    if h.to_login and (b.to_login or not b.answered):
        return "login", "both reads ended on a login path"
    if h.status in (404, 410) and b.status in (404, 410):
        return "not_found", f"both reads got {h.status}"
    if role == "past_end":
        if missing:
            return None, "a missing path answered without 404: soft 404 or real page, by eye"
        if h.success and b.success:
            if h.items == 0 and b.items == 0:
                if listing_items >= 3:
                    return "empty", "past the end: no items in either read, listing had items"
                return None, "no items past the end, but the listing had too few to compare"
            if h.items >= 1 and b.items >= 1:
                return "ok", "past the end still lists items in both reads"
    if h.content(role) and b.content(role):
        return "ok", "both reads show content"
    if (
        role == "home"
        and h.success
        and b.success
        and h.title
        and h.title == b.title
        and min(h.text_length, b.text_length) >= SHORT_TEXT
    ):
        return "ok", "a short home page, the same title and text in both reads"
    if h.status is not None and h.status >= 400 and b.content(role):
        return "challenge", f"httpx got {h.status}, the browser got the content"
    if h.refused and b.refused:
        return "block", f"both reads refused ({h.status}, {b.status})"
    if h.status in (500, 502, 504) and b.status in (500, 502, 504):
        return "error_page", f"both reads got a server error ({h.status}, {b.status})"
    if h.content(role) and h.text_length >= RICH_TEXT and (b.refused or not b.answered):
        why = "refused" if b.refused else "got no answer"
        return "ok", f"httpx shows rich content; the browser {why}"
    return None, "the pair does not match a rule"


def accepted(truth: str, guard: str) -> bool:
    return guard in ACCEPTED.get(truth, frozenset())
