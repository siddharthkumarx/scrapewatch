"""The truth table of the battle (docs/battle.md)."""

from __future__ import annotations

import pytest

from battle.truth import ACCEPTED, FINE, PROBLEMS, TRUTH_LABELS, Read, accepted, decide

PAGE = Read(200, "https://shop.test/", text_length=5000, items=24, title="Shop")
NONE = Read(None)
DEEP = Read(200, "https://shop.test/a/b", text_length=5000, items=24, title="Shop")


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
    ],
)
def test_decided(role: str, h: Read, b: Read, kw: dict[str, int], truth: str) -> None:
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
def test_undecided_pairs_go_to_review(role: str, h: Read, b: Read, kw: dict[str, int]) -> None:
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
