"""One response must never switch the guard off or stall the scraper.

Repros of W-14 and W-15 of the audit of 2026-12-11: a codec name in the charset made the
guard raise, so the page kept the default label ``ok``; crafted 64 KiB pages cost 2.2 to
4.6 s of CPU in three backtracking regexes.
"""

from __future__ import annotations

import time

import pytest

import scrapewatch
from scrapewatch.guard import features as features_mod
from scrapewatch.guard.classify import classify
from scrapewatch.guard.features import decode_window, extract_features, page_encoding

HTML = {"content-type": "text/html; charset=utf-8"}
CAPTCHA_PAGE = (
    b"<html><head><title>Access to this page has been denied</title></head>"
    b"<body><div id='px-captcha'></div></body></html>"
)
CODECS = ["hex", "base64", "rot13", "zlib", "bz2", "uu", "punycode", "unicode_escape", "idna"]


@pytest.mark.parametrize("charset", CODECS)
def test_a_codec_name_in_the_header_charset_does_not_blind_the_guard(charset: str) -> None:
    with scrapewatch.watch("blind") as w:
        ev = w.record_response(
            "https://shop.test/p/1",
            status=200,
            body=CAPTCHA_PAGE,
            headers={"content-type": f"text/html; charset={charset}"},
        )
    assert ev is not None
    assert ev.monitor_error is None
    assert ev.guard.label.value == "captcha", ev.guard.signals


@pytest.mark.parametrize("charset", CODECS)
def test_a_codec_name_in_a_meta_charset_does_not_blind_the_guard(charset: str) -> None:
    body = f'<meta charset="{charset}">'.encode() + CAPTCHA_PAGE
    result = classify(status=200, headers={"content-type": "text/html"}, body=body)
    assert result.label.value == "captcha"


def test_only_page_encodings_are_used() -> None:
    assert page_encoding("UTF-8") == "utf-8"
    assert page_encoding("windows-1252") == "cp1252"
    assert page_encoding("Shift_JIS") == "shift_jis"
    assert page_encoding("windows-874") == "cp874"
    assert page_encoding("x-mac-cyrillic") == "mac-cyrillic"
    for name in [*CODECS, "no-such-codec", "", None]:
        assert page_encoding(name) is None
    assert decode_window("café".encode(), "hex") == "café"


def test_a_guard_that_fails_labels_the_response_unknown_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(**_kw: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("scrapewatch.runtime.extract_features", broken)
    with scrapewatch.watch("broken") as w:
        ev = w.record_response("https://shop.test/p/1", status=200, headers=HTML, body=b"<p>x</p>")
    assert ev is not None
    assert ev.guard.label.value == "unknown"
    assert ev.monitor_error is not None
    assert w.verdict.status.value != "pass"  # monitoring errors warn


HOSTILE_UNITS = [
    b"<",
    b"<title>",
    b"<input ",
    b"<input type ",
    b"<script ",
    b"<style ",
    b"<!--",
    b"<a <b ",
    b"> no products ",
    b"> ",
    b"<meta http-equiv=refresh content=0;url=",
]
# The README's p50 for a normal 64 KiB page is about 1 ms; the slowest crafted page below
# takes under 10 ms on a laptop. 0.25 s leaves room for a slow CI runner while still failing
# the quadratic patterns, which took 2 to 5 s.
WORST_CASE_SECONDS = 0.25


@pytest.mark.parametrize("unit", HOSTILE_UNITS, ids=[u.decode()[:12] for u in HOSTILE_UNITS])
def test_guard_time_on_a_hostile_64k_page_is_bounded(unit: bytes) -> None:
    classify(status=200, headers=HTML, body=b"<p>warm</p>")  # rules loaded and compiled
    body = unit * (65536 // len(unit))
    t0 = time.perf_counter()
    classify(status=200, headers=HTML, body=body, url="https://shop.test/")
    assert time.perf_counter() - t0 < WORST_CASE_SECONDS


@pytest.mark.parametrize(
    ("window", "title"),
    [
        ("<title>Shop</title>", "Shop"),
        ("<TITLE lang='en'>Shop &amp; Co</TITLE >", "Shop & Co"),
        ("<title>One</title><title>Two</title>", "One"),
        ("<title>Open only", None),
        ("<titles>x</titles><title>Real</title>", "Real"),
        ("<title>a</titlex>b</title>", "a b"),
        ("<title>\n  Multi\n  line </title>", "Multi line"),
    ],
)
def test_title_is_read_as_before(window: str, title: str | None) -> None:
    f = extract_features(status=200, headers=HTML, body=window, request_url=None, final_url=None)
    assert f.title == title


def test_tag_and_password_patterns_stop_at_the_next_tag() -> None:
    assert features_mod._PASSWORD_RE.search("<input name=p type='password'>")
    assert not features_mod._PASSWORD_RE.search("<input name=q> type=password")
    assert features_mod.visible_text("<p>Hello <b>world</b></p>") == "Hello world"
