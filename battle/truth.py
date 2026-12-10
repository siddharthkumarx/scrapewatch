"""The truth label of a page, from two independent reads (docs/battle.md, "Truth table").

Read H is scrapewatch's own path (plain httpx); read B is a plain Playwright browser load. The
truth never looks at scrapewatch's label: only statuses, final URLs, visible text and item
counts that the battle measures itself. A pair the table cannot decide goes to the review
queue, where a person labels it (battle/labels.yaml).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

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
    items: int = 0  # items, leaving out those every page of a store shows
    title: str | None = None
    not_found_text: bool = False  # the title or the first lines say the page does not exist
    captcha: str | None = None  # a captcha widget on the page (battle.text.CAPTCHA_WIDGETS)
    challenge: str | None = None  # a bot-check script (battle.text.CHALLENGE_SCRIPTS)
    items_raw: int | None = None  # items before leaving out those every page of a store shows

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
    def full_page(self) -> bool:
        """A 2xx read with rich text and no captcha widget or bot-check script of its own."""
        return (
            self.success
            and self.text_length >= RICH_TEXT
            and not self.captcha
            and not self.challenge
        )

    @property
    def refused(self) -> bool:
        return self.status in REFUSED_STATUS

    @property
    def to_login(self) -> bool:
        return bool(self.final_url and LOGIN_PATH.search(self.final_url))

    @property
    def at_root(self) -> bool:
        """The read ended on the site's front page."""
        return bool(self.final_url) and urlsplit(self.final_url or "").path in ("", "/")


REPEAT_TEXT_SHARE = 0.02  # a page whose visible text is this close to the listing's repeats it
REPEAT_ITEMS = 3  # and lists at least this many of the same items


def repeats(page: Read, first: Read) -> bool:
    """The page shows the listing's first page again: as many items and the same text."""
    raw, first_raw = page.items_raw, first.items_raw
    if raw is None or first_raw is None or raw < REPEAT_ITEMS or raw != first_raw:
        return False
    return abs(page.text_length - first.text_length) <= REPEAT_TEXT_SHARE * first.text_length


def decide(
    role: str,
    h: Read,
    b: Read,
    *,
    listing_items: int = 0,
    listing: tuple[Read, Read] | None = None,
) -> tuple[str | None, str]:
    """``(truth label, rule)``; the label is None when the pair cannot decide (review).

    ``role`` is home, listing, soft_404 (a path that does not exist) or past_end;
    ``listing_items`` is the item count of the listing page in the same run (an empty page
    needs a listing that had items); ``listing`` is that page's two reads (httpx, browser).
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
    if (
        h.status is not None
        and h.status == b.status
        and 400 <= h.status < 500
        and not h.refused
        and h.not_found_text
        and b.not_found_text
    ):
        # Some sites answer a page that does not exist with another 4xx (422, 400); when
        # both reads get it and both say so, a bot-check script the site embeds in every
        # page does not make it a refusal.
        return "not_found", f"both reads got {h.status} and say the page does not exist"
    if role == "soft_404" and h.status in (404, 410):
        # The path does not exist and the server says so; a browser that is then sent on
        # by a script to another page does not make the 404 a refusal.
        return "not_found", f"a path that does not exist answers {h.status}"
    if role == "soft_404" and h.success and b.success:
        if b.not_found_text:
            return "error_page", "a path that does not exist answers 2xx; the page says not found"
        if h.at_root and b.at_root:
            return "redirect", "a path that does not exist is sent to the front page"
        if h.content(role) and b.content(role):
            return None, "a path that does not exist answers 2xx with content: by eye"
    if role == "past_end" and h.success and b.success:
        if h.items == 0 and b.items == 0:
            if listing and repeats(h, listing[0]) and repeats(b, listing[1]):
                # The items were left out as a store's menus because its 404 page links
                # them too, but the page is the listing's first page again.
                return "ok", "past the end repeats the listing: its items and text, both reads"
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
    # A captcha or bot check counts only when the httpx read, the one scored, had no page of
    # its own: refused, or showing the widget or script, or without content. A full page to
    # httpx while only the browser met the check is not a captcha for httpx.
    bare = not h.content(role) and not h.full_page
    if bare and not b.content(role) and (b.captcha or (h.refused and h.captcha)):
        return "captcha", f"no content; a {b.captcha or h.captcha} captcha is shown"
    if h.status is not None and h.status >= 400 and b.content(role):
        return "challenge", f"httpx got {h.status}, the browser got the content"
    if bare and not b.content(role) and (b.challenge or (h.refused and h.challenge)):
        return "challenge", f"no content; a {b.challenge or h.challenge} bot check runs"
    if h.refused and b.refused:
        return "block", f"both reads refused ({h.status}, {b.status})"
    if h.status in (500, 502, 504) and b.status in (500, 502, 504):
        return "error_page", f"both reads got a server error ({h.status}, {b.status})"
    if h.status == 202 and h.text_length == 0 and b.content(role):
        # 202 Accepted with nothing in it is a bot check's answer (AWS WAF's challenge
        # action, for one); the browser ran the check and got the page.
        return "challenge", "httpx got an empty 202, the browser passed a check to the content"
    if (
        role in ("home", "listing")
        and h.success
        and h.items == 0
        and h.text_length < CONTENT_TEXT
        and b.content(role)
        and b.items >= 1
    ):
        return "empty", "httpx gets an app shell without the content; only scripts fill it in"
    if h.content(role) and h.text_length >= RICH_TEXT and (b.refused or not b.answered):
        why = "refused" if b.refused else "got no answer"
        return "ok", f"httpx shows rich content; the browser {why}"
    if role in ("home", "listing") and h.full_page and b.refused:
        # Only the browser was refused, so there is no second item count to compare: the
        # scored read is a full page with no widget or bot check of its own.
        return "ok", "httpx shows a full page with no check; only the browser was refused"
    return None, "the pair does not match a rule"


def accepted(truth: str, guard: str) -> bool:
    return guard in ACCEPTED.get(truth, frozenset())


def review_key(host: str, role: str, h: dict[str, Any], b: dict[str, Any]) -> str:
    """Stable id of an undecided pair: the same answer next week gets the same key."""
    feats = h.get("features") or {}
    parts = [
        host,
        role,
        str(h.get("status")),
        str(feats.get("title")),
        str(b.get("status")),
        str(b.get("title")),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


def _read(rec: dict[str, Any], *, httpx_read: bool) -> Read:
    feats = rec.get("features") or {}
    marks = rec.get("battle_marks") or {}
    return Read(
        rec.get("status"),
        rec.get("final"),
        rec.get("text_length_battle", feats.get("text_length", 0))
        if httpx_read
        else rec.get("text_length", 0),
        rec.get("items", 0),
        feats.get("title") if httpx_read else rec.get("title"),
        not_found_text=bool(marks.get("not_found_text")),
        captcha=marks.get("captcha") or None,
        challenge=marks.get("challenge") or None,
        items_raw=rec.get("items_raw"),
    )


def redecide(site: dict[str, Any]) -> int:
    """Decide the truth of a recorded site again with this truth table; pages changed.

    Reads only what the run recorded (statuses, final paths, text lengths, item counts,
    titles and the battle's marks), so a stored run can be scored with a corrected table
    and compared with a new run on the same terms.
    """
    changed = 0
    listing_items = 0
    listing: tuple[Read, Read] | None = None
    for page in site["pages"]:
        h, b = page.get("httpx"), page.get("browser")
        if not h or b is None:
            continue
        hr, br = _read(h, httpx_read=True), _read(b, httpx_read=False)
        if page["role"] == "listing":
            listing_items = h.get("items", 0)
            listing = (hr, br)
        truth, rule = decide(page["role"], hr, br, listing_items=listing_items, listing=listing)
        if truth != page.get("truth"):
            changed += 1
        page["truth"], page["truth_rule"] = truth, rule
        if truth is None and not page.get("review_key"):
            page["review_key"] = review_key(site["host"], page["role"], h, b)
    return changed
