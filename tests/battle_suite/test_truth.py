"""The truth table of the battle (docs/battle.md)."""

from __future__ import annotations

from typing import Any

import pytest

from battle.truth import ACCEPTED, FINE, PROBLEMS, TRUTH_LABELS, Read, accepted, decide

PAGE = Read(200, "https://shop.test/", text_length=5000, items=24, title="Shop")
NONE = Read(None)
DEEP = Read(200, "https://shop.test/a/b", text_length=5000, items=24, title="Shop")
LIST_H = Read(200, text_length=6394, items=37, items_raw=37, title="Products")
LIST_B = Read(200, text_length=1675, items=37, items_raw=37, title="Products")


@pytest.mark.parametrize(
    ("role", "h", "b", "kw", "truth"),
    [
        ("home", PAGE, PAGE, {}, "ok"),
        ("listing", PAGE, PAGE, {}, "ok"),
        ("home", NONE, NONE, {}, "unreachable"),
        ("home", Read(429), PAGE, {}, "rate_limit"),
        ("home", Read(401), Read(401), {}, "login"),
        ("listing", Read(403, text_length=300), PAGE, {}, "challenge"),
        ("listing", Read(503, text_length=300), PAGE, {}, "challenge"),
        ("home", Read(403), Read(403), {}, "block"),
        ("home", Read(403), Read(429), {}, "block"),
        ("home", Read(502), Read(502), {}, "error_page"),
        ("past_end", Read(404), Read(404), {}, "not_found"),
        (
            "past_end",
            Read(200, text_length=900, items=0),
            Read(200, text_length=900, items=0),
            {"listing_items": 20},
            "empty",
        ),
        (
            "past_end",
            Read(200, text_length=900, items=3),
            Read(200, text_length=900, items=3),
            {"listing_items": 20},
            "ok",
        ),
        ("listing", PAGE, Read(403), {}, "ok"),
        ("soft_404", Read(404), Read(404), {}, "not_found"),
        # a missing path answers 404; a script then sends the browser to the home page
        ("soft_404", Read(404, text_length=0), PAGE, {}, "not_found"),
        # an empty 202 (a bot check's answer) that the browser gets past
        ("home", Read(202, text_length=0), PAGE, {}, "challenge"),
        (
            "soft_404",
            Read(200, "https://x.test/a/sw", 900, title="Shop"),
            Read(200, "https://x.test/a/sw", 900, title="Page not found", not_found_text=True),
            {},
            "error_page",
        ),
        (
            "soft_404",
            Read(200, "https://x.test/", 900, items=4),
            Read(200, "https://x.test/", 900, items=4),
            {},
            "redirect",
        ),
        ("home", Read(403), Read(403, captcha="datadome"), {}, "captcha"),
        (
            "listing",
            Read(200, text_length=50),
            Read(200, text_length=40, captcha="hcaptcha"),
            {},
            "captcha",
        ),
        ("home", Read(503), Read(503, challenge="cloudflare"), {}, "challenge"),
        ("listing", Read(200, text_length=40), PAGE, {}, "empty"),
        ("listing", PAGE, NONE, {}, "ok"),
        (
            "home",
            Read(200, text_length=150, title="Tiny"),
            Read(200, text_length=160, title="Tiny"),
            {},
            "ok",
        ),
        (
            "home",
            Read(200, "https://x.test/account/login"),
            Read(200, "https://x.test/account/login"),
            {},
            "login",
        ),
        # past the end, the page is the listing again: its items were left out as menus
        # because the store's 404 page links them too, but text and raw count are page 1's
        (
            "past_end",
            Read(200, text_length=6400, items=0, items_raw=37),
            Read(200, text_length=1675, items=0, items_raw=37),
            {"listing_items": 37, "listing": (LIST_H, LIST_B)},
            "ok",
        ),
        # the same raw count but much less text: the grid is empty, the menus remain
        (
            "past_end",
            Read(200, text_length=3400, items=0, items_raw=37),
            Read(200, text_length=900, items=0, items_raw=37),
            {"listing_items": 37, "listing": (LIST_H, LIST_B)},
            "empty",
        ),
        # httpx got the site's full page; only the browser met a captcha
        (
            "listing",
            Read(200, text_length=24000, items=0, title="Jobs"),
            Read(403, text_length=266, captcha="turnstile", challenge="cloudflare"),
            {},
            "ok",
        ),
        # httpx shows the captcha itself: still a captcha
        (
            "listing",
            Read(200, text_length=24000, captcha="turnstile"),
            Read(403, text_length=266, captcha="turnstile"),
            {},
            "captcha",
        ),
        # a page that does not exist answers 422 to both reads, both say so; the site's
        # bot-check script on every page does not make it a refusal
        (
            "past_end",
            Read(422, text_length=1959, items=1, not_found_text=True, challenge="aws"),
            Read(422, text_length=1342, items=1, not_found_text=True, challenge="aws"),
            {"listing_items": 20},
            "not_found",
        ),
    ],
)
def test_decided(role: str, h: Read, b: Read, kw: dict[str, Any], truth: str) -> None:
    label, rule = decide(role, h, b, **kw)
    assert label == truth, rule


@pytest.mark.parametrize(
    ("role", "h", "b", "kw"),
    [
        # a missing path answered 200 with content and no not-found text: a person decides
        ("soft_404", DEEP, DEEP, {}),
        # no items past the end, but the listing had too few to compare
        ("past_end", Read(200, text_length=900), Read(200, text_length=900), {"listing_items": 1}),
        # httpx got a thin 200 page with a few items, the browser more: by eye
        ("listing", Read(200, text_length=40, items=2), PAGE, {}),
        # a short httpx page while the browser was refused
        ("home", Read(200, text_length=300), Read(403), {}),
    ],
)
def test_undecided_pairs_go_to_review(role: str, h: Read, b: Read, kw: dict[str, Any]) -> None:
    label, rule = decide(role, h, b, **kw)
    assert label is None
    assert rule


def test_vocabularies() -> None:
    assert set(ACCEPTED) | {"unreachable"} == set(TRUTH_LABELS)
    assert FINE.isdisjoint(PROBLEMS)
    assert set(ACCEPTED) == FINE | PROBLEMS
    assert accepted("challenge", "block")
    assert accepted("empty", "error_page")
    assert not accepted("ok", "empty")
    assert accepted("not_found", "ok")
    assert not accepted("not_found", "block")


def test_redecide_scores_a_stored_site_again() -> None:
    from battle.truth import redecide

    page = {"status": 200, "final": "/", "text_length": 5000, "items": 24, "title": "Shop"}
    site: dict[str, Any] = {
        "host": "shop.test",
        "pages": [
            {
                "role": "soft_404",
                "httpx": {"status": 404, "final": "/zz", "features": {"title": "Not found"}},
                "browser": page,
                "truth": "challenge",
                "truth_rule": "httpx got 404, the browser got the content",
            },
            {
                "role": "home",
                "httpx": {"status": 202, "final": "/", "text_length_battle": 0, "items": 0},
                "browser": page,
                "truth": "empty",
            },
            {"role": "listing", "httpx": None, "browser": None, "truth": None},
        ],
    }
    assert redecide(site) == 2
    assert [p["truth"] for p in site["pages"]] == ["not_found", "challenge", None]
    assert site["pages"][2].get("review_key") is None
