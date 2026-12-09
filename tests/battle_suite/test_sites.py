"""The battle's site list keeps the hard rules (docs/battle.md)."""

from __future__ import annotations

from collections import Counter

import pytest

from battle.polite import forbidden_host
from battle.sites import CATEGORIES, PRIVATE_PATH, load_sites


def test_the_list_has_250_to_300_sites_in_every_category() -> None:
    sl = load_sites()
    assert 250 <= len(sl.sites) <= 300
    counts = Counter(s.category for s in sl.sites)
    assert set(counts) <= set(CATEGORIES)


def test_no_site_is_on_the_never_read_list_or_banned_by_its_terms() -> None:
    for s in load_sites().sites:
        assert not forbidden_host(s.host), s.host
        assert s.terms.result in ("no_ban", "none_found"), s.host
        assert s.robots.allowed, s.host


def test_every_skip_has_a_reason_and_a_date() -> None:
    sl = load_sites()
    assert sl.skipped
    for s in sl.skipped:
        assert s.reason
        assert s.checked


def test_no_page_is_private_or_a_search() -> None:
    for s in load_sites().sites:
        for path in (s.home, s.listing, s.soft_404, s.past_end.template if s.past_end else ""):
            assert not PRIVATE_PATH.search(path), (s.host, path)


@pytest.mark.parametrize(
    ("host", "forbidden"),
    [
        ("www.amazon.com", True),
        ("smile.amazon.co.uk", True),
        ("x.com", True),
        ("www.reddit.com", True),
        ("www.ebay.de", True),
        ("books.toscrape.com", False),
        ("boxed.com", False),
    ],
)
def test_forbidden_hosts(host: str, forbidden: bool) -> None:
    assert forbidden_host(host) is forbidden
