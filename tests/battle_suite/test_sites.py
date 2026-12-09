"""The battle's site list keeps the hard rules (docs/battle.md)."""

from __future__ import annotations

from collections import Counter

import pytest

from battle.polite import MAX_PAGE_READS_PER_SITE, forbidden_host
from battle.sites import PRIVATE_PATH, TIERS, Site, load_sites
from battle.vault import have_vault

# Every tier but practice holds at least this many sites. The practice tier holds every
# practice and demo site the survey could use: far fewer than 150 such sites exist
# (docs/battle.md, "The site list").
TIER_MIN = 150

# The site list is private (battle/vault.py). Its tests run where the vault is checked out,
# and a failure names the site's position in the list, never its host.
needs_vault = pytest.mark.skipif(not have_vault(), reason="the battle vault is not checked out")


@needs_vault
def test_the_list_has_1000_sites_in_five_tiers() -> None:
    sl = load_sites()
    assert len(sl.sites) >= 1000
    tiers: Counter[str] = Counter(s.tier for s in sl.sites)
    assert set(tiers) == set(TIERS)
    for tier in TIERS:
        if tier != "practice":
            assert tiers[tier] >= TIER_MIN, (tier, tiers[tier])


@needs_vault
def test_every_plan_keeps_the_read_cap_and_reads_a_missing_page() -> None:
    for i, s in enumerate(load_sites().sites):
        assert s.plan_reads() <= MAX_PAGE_READS_PER_SITE, i
        assert "soft_404" in s.plan(), i
        assert s.robots.checked, i
        assert s.terms.checked, i


@needs_vault
def test_no_site_is_on_the_never_read_list_or_banned_by_its_terms() -> None:
    for i, s in enumerate(load_sites().sites):
        assert not forbidden_host(s.host), i
        assert s.terms.result in ("no_ban", "none_found"), i
        assert s.robots.allowed, i


@needs_vault
def test_every_skip_has_a_reason_and_a_date() -> None:
    sl = load_sites()
    assert sl.skipped
    for s in sl.skipped:
        assert s.reason
        assert s.checked


@needs_vault
def test_no_page_is_private_or_a_search() -> None:
    for i, s in enumerate(load_sites().sites):
        for path in (s.home, s.listing, s.soft_404, s.past_end.template if s.past_end else ""):
            assert not PRIVATE_PATH.search(path), i


@pytest.mark.parametrize(
    ("host", "forbidden"),
    [
        ("www.amazon.com", True),
        ("smile.amazon.co.uk", True),
        ("x.com", True),
        ("www.reddit.com", True),
        ("www.ebay.de", True),
        ("books.toscrape.com", False),
        ("shop.example", False),
    ],
)
def test_forbidden_hosts(host: str, forbidden: bool) -> None:
    assert forbidden_host(host) is forbidden


def _site(**over: object) -> Site:
    base: dict[str, object] = {
        "host": "shop.test",
        "tier": "public",
        "category": "blog",
        "kind": "blog",
        "home": "/",
        "listing": "/posts/",
        "items": "/posts/(\\d+)",
        "soft_404": "/posts/sw-battle-no-such-page",
        "robots": {"allowed": True, "source": "robots.txt", "checked": "2026-12-09"},
        "terms": {"result": "no_ban", "checked": "2026-12-09", "by": "battle terms screen"},
    }
    return Site.model_validate(base | over)


def test_eight_reads_fit_home_listing_soft_404_and_past_end() -> None:
    paged = _site(past_end={"template": "/posts/page/{n}/", "hint": 9})
    assert paged.plan() == ["home", "listing", "soft_404", "past_end"]
    assert paged.plan_reads() == MAX_PAGE_READS_PER_SITE == 8
    assert _site().plan() == ["home", "listing", "soft_404"]
    assert _site(listing="/").plan() == ["listing", "soft_404"]
