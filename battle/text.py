"""Plain HTML helpers for the battle, independent of scrapewatch's own feature extraction.

The truth side of the battle must not reuse the guard's code, so it has its own small tools:
visible text, links and item counts. They read a body in memory and keep nothing of it.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from urllib.parse import urljoin, urlsplit

_DROP = re.compile(
    r"<!--.*?-->|<(script|style|noscript|template|svg|head)\b[^>]*>.*?</\1\s*>", re.S | re.I
)
_BREAK = re.compile(r"<\s*(?:br|/p|/li|/div|/h[1-6]|/tr|/td|/section|/article)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_HREF = re.compile(
    r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", re.S | re.I
)
_TITLE = re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.S | re.I)


def visible_text(body: str) -> str:
    """Text a reader would see, block elements on their own lines, spaces collapsed."""
    text = _DROP.sub(" ", body)
    text = _BREAK.sub("\n", text)
    text = html.unescape(_TAG.sub(" ", text))
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def title_of(body: str) -> str | None:
    m = _TITLE.search(body)
    if not m:
        return None
    return " ".join(html.unescape(_TAG.sub(" ", m.group(1))).split())[:200] or None


def links(body: str, base_url: str) -> list[tuple[str, str]]:
    """(absolute URL without fragment, link text) for every <a href> in the body."""
    out = []
    for href, inner in _HREF.findall(body):
        href = html.unescape(href.strip())
        if href.startswith(("mailto:", "tel:", "javascript:", "data:")):
            continue
        url = urljoin(base_url, href).split("#", 1)[0]
        out.append((url, " ".join(html.unescape(_TAG.sub(" ", inner)).split())[:120]))
    return out


def same_site_paths(body: str, base_url: str) -> set[str]:
    """Paths (with query) of links to the page's own host."""
    host = urlsplit(base_url).hostname
    out = set()
    for url, _ in links(body, base_url):
        parts = urlsplit(url)
        if parts.hostname == host:
            out.add(parts.path + (f"?{parts.query}" if parts.query else ""))
    return out


def item_ids(body: str, base_url: str, item: str) -> set[str]:
    """Identities of the items on a page (see :func:`count_items` for ``item``).

    A pattern without groups has no identity: each match is numbered, so such items are
    counted but cannot be compared between pages.
    """
    if item.startswith("path:"):
        pat = re.compile(item[5:])
        return {p for p in same_site_paths(body, base_url) if pat.search(p)}
    pat = re.compile(item, re.I)
    if pat.groups == 0:
        return {f"#{i}" for i, _ in enumerate(pat.finditer(body))}
    found = set()
    for m in pat.finditer(body):
        groups = [g for g in m.groups() if g]
        if groups:
            found.add(groups[0])
    return found


def count_items(body: str, base_url: str, item: str, chrome: set[str] | None = None) -> int:
    """Distinct items on a page, leaving out ``chrome`` (items the home page also shows).

    ``item`` is a regular expression. When it starts with ``path:`` it is matched against
    the path of every same-host link; otherwise it is searched in the HTML and its first
    non-empty group is the item's identity (distinct identities are counted); a pattern
    without groups counts its matches (such as ``<article\\b``). Product links in menus and
    footers appear on every page, so ``chrome`` holds the ids found on the home page.
    """
    ids = item_ids(body, base_url, item)
    if chrome:
        ids = {i for i in ids if i.startswith("#") or i not in chrome}
    return len(ids)


def max_page(paths: Iterable[str], template: str) -> int | None:
    """Highest page number among links that fit ``template`` (with ``{n}``)."""
    before, _, after = template.partition("{n}")
    pat = re.compile(re.escape(before) + r"(\d{1,5})" + re.escape(after) + r"(?:$|[&#])")
    nums = [int(m.group(1)) for p in paths if (m := pat.search(p))]
    return max(nums) if nums else None


_OF_TOTAL = re.compile(r"\bpage\s+\d{1,5}\s+(?:of|/)\s+(\d{1,5})\b", re.I)


def total_pages(body: str) -> int | None:
    """N from a "Page 1 of N" line in the visible text, if the page has one."""
    m = _OF_TOTAL.search(visible_text(body))
    return int(m.group(1)) if m else None
