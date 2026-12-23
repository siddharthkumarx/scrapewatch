"""One response must never switch the guard off or stall the scraper.

Repros of W-14 and W-15 of the audit of 2026-12-11: a codec name in the charset made the
guard raise, so the page kept the default label ``ok``; crafted 64 KiB pages cost 2.2 to
4.6 s of CPU in three backtracking regexes.
"""

from __future__ import annotations

import time
from collections.abc import Callable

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
    def broken(*_args: object, **_kw: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("scrapewatch.runtime.classify_body", broken)
    with scrapewatch.watch("broken") as w:
        ev = w.record_response("https://shop.test/p/1", status=200, headers=HTML, body=b"<p>x</p>")
    assert ev is not None
    assert ev.guard.label.value == "unknown"
    assert ev.monitor_error is not None
    assert w.verdict.status.value == "hold"  # the one page of the run could not be read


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


# --- a page that is read on (up to four windows), and pages far larger than that -----------

# Next to no text in the first window makes the guard read four windows, so these cost four
# times a 64 KiB page. Before 0.3.0's bound on the notice patterns (OWN_SEARCH_CHARS) the
# first three took 0.27 to 0.29 s; now the slowest takes about 0.1 s on a laptop.
READ_ON_UNITS = [b"<>", b" ", b"\n", b"\r\n", b"<p>", b"<li>", b"<tr><td>", b"</p>", b"<div >"]
PAGE_HEADS = [b"<html><head><title>Shop</title></head><body>", b'{"data":[', b""]


def _best_of_three(body: bytes, headers: dict[str, str]) -> float:
    best = 9.0
    for _ in range(3):
        t0 = time.perf_counter()
        classify(status=200, headers=headers, body=body, url="https://shop.test/list?page=2")
        best = min(best, time.perf_counter() - t0)
    return best


@pytest.mark.parametrize("unit", READ_ON_UNITS, ids=[repr(u)[2:-1] for u in READ_ON_UNITS])
def test_guard_time_on_a_hostile_page_that_is_read_on_is_bounded(unit: bytes) -> None:
    classify(status=200, headers=HTML, body=b"<p>warm</p>")
    for head in PAGE_HEADS:
        body = head + unit * ((4 * 65536 - len(head)) // len(unit))  # read whole, no text
        assert _best_of_three(body, HTML) < WORST_CASE_SECONDS, (head, unit)


def test_a_notice_behind_a_long_run_of_tags_is_still_found() -> None:
    notice = b"<main><p>Sorry, there are no products found.</p></main>"
    script = b"<script>" + b"var a = 1;\n" * 9000 + b"</script>"  # 99 KiB that is not markup
    near = b"<html><head><title>Shop</title>" + script + b"</head><body>" + notice
    far = b"<html><head><title>Shop</title></head><body>" + b"<i></i>" * 12000 + notice
    for body in (near, far):  # both are read on: the notice is past the first window
        assert len(body) > 65536
        result = classify(status=200, headers=HTML, body=body + b"</body></html>")
        assert (result.label.value, result.rule_id) == ("empty", "generic.empty.no_results")


def test_on_a_long_page_a_notice_pattern_is_tried_only_where_text_follows_a_tag() -> None:
    from scrapewatch.guard.rules import begins_with_text, bundled_rules

    rules = bundled_rules()
    words = rules.after_tag(r">\s*(?:sorry[,!.]?\s*)?no products found")
    assert words is not None
    assert words.pattern == r"(?:sorry[,!.]?\s*)?no products found"
    # Not that shape, or the words could begin with a tag, a space or nothing: searched as usual.
    for regex in [
        r"<ul>\s*</ul>",
        r">\s*<b>sorry",
        r">\s*(?:sorry)?",
        r">\s*\s?no",
        r">\s*.o",
        ">",
    ]:
        assert rules.after_tag(regex) is None, regex
    assert begins_with_text("(?:a|b)c")
    assert not begins_with_text("(?:a|<b>)c")
    assert not begins_with_text("[^a]c")
    assert not begins_with_text("(")  # no pattern at all: searched as usual, which reports it
    own = "<p> a</p><div>\n  b <b>c</b></div>" + "<i></i>" * 5
    assert features_mod.text_starts(own) == [own.index("a"), own.index("b <b>"), own.index("c</b>")]
    assert features_mod.text_starts("<p>x" * (features_mod.TEXT_STARTS_MAX + 1)) is None


MB = 1024 * 1024
# Built inside the test and dropped after it: seven pages of 20 MB held for the whole run
# would count into the memory another test measures.
TWENTY_MB: dict[str, Callable[[], bytes]] = {
    "a list": lambda: (
        b"<html><head><title>Shop</title></head><body><ul>"
        + b"<li><a href='/p/1'>Trail shoes</a> <b>49.90 EUR</b></li>" * (20 * MB // 56)
    ),
    "tags": lambda: b"<>" * (10 * MB),
    "spaces": lambda: b" " * (20 * MB),
    "one script": lambda: b"<script>" + b"a=1;" * (5 * MB) + b"</script><p>x</p>",
    "bytes that are no text": lambda: b"\xff" * (20 * MB),
    "json rows": lambda: b"[" + b'{"a":1,"b":"x"},' * (20 * MB // 16) + b'{"a":1}]',
    "json brackets": lambda: b"[" * (20 * MB),
}


@pytest.mark.parametrize("kind", sorted(TWENTY_MB))
def test_guard_time_on_a_page_of_20_mb_is_bounded(kind: str) -> None:
    body = TWENTY_MB[kind]()
    assert len(body) >= 20 * MB
    headers = {"content-type": "application/json"} if kind.startswith("json") else HTML
    classify(status=200, headers=headers, body=b"<p>warm</p>")
    assert _best_of_three(body, headers) < WORST_CASE_SECONDS


def test_a_thousand_pages_in_a_row_keep_no_memory_per_page() -> None:
    import tracemalloc

    page = b"<html><head><title>Shop</title></head><body>" + b"<p>Trail shoes 49.90</p>" * 900
    block = b"<html><head><title>Access denied</title></head><body>Access denied</body></html>"
    with scrapewatch.watch("in-a-row") as w:
        for i in range(100):  # warm: rules, caches, the first events
            w.record_response(f"https://shop.test/p/{i}", status=200, headers=HTML, body=page)
        tracemalloc.start()
        try:
            before = tracemalloc.get_traced_memory()[0]
            for i in range(1000):
                body, status = (block, 403) if i % 10 == 0 else (page, 200)
                w.record_response(
                    f"https://shop.test/p/{i}", status=status, headers=HTML, body=body
                )
            grown = tracemalloc.get_traced_memory()[0] - before
        finally:
            tracemalloc.stop()
    assert grown < 1_000_000  # under 1 KiB a page; 10,000 factory pages grew by 1.6 MiB
