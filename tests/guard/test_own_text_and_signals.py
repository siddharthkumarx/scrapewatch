"""The features and signals that rules 2026.12.5 added: what each one reads and where it stops."""

from __future__ import annotations

import json
from typing import Any

import pytest

from scrapewatch.guard.classify import (
    classify,
    classify_features,
    headline_parts,
    locale_changed,
)
from scrapewatch.guard.features import (
    NAMED_BOXES,
    Features,
    extract_features,
    json_empty,
    json_error,
    main_text,
    measure_own_text,
    other_readings,
    own_markup,
)
from scrapewatch.guard.rules import (
    PHRASE_MAX,
    GuardRuleSet,
    bundled_rules,
    norm_phrase,
    validate_rules_file,
)

HTML = {"content-type": "text/html; charset=utf-8"}


def feats(body: str | bytes, **kw: Any) -> Features:
    args: dict[str, Any] = {"status": 200, "headers": HTML, "request_url": None, "final_url": None}
    args.update(kw)
    return extract_features(body=body, **args)


def one_rule(*signals: dict[str, Any]) -> GuardRuleSet:
    """A rule set of one rule whose only group holds ``signals``."""
    return GuardRuleSet.model_validate(
        {
            "schema_version": 1,
            "rules_version": "t",
            "rules": [
                {"id": "t.block", "label": "block", "confidence": 0.5, "any": [{"all": [*signals]}]}
            ],
        }
    )


def matches(features: Features, *signals: dict[str, Any]) -> bool:
    return classify_features(features, one_rule(*signals)).rule_id == "t.block"


# --- the page's own text ----------------------------------------------------------------------


def test_own_text_leaves_out_links_menus_header_and_footer() -> None:
    page = (
        "<html><body><header>Shop <a href='/'>Home</a></header><nav><a href='/a'>Bags</a></nav>"
        "<main><h1>Access Denied</h1><p>Nothing here for you.</p>"
        "<select><option>English</option></select><button>Back</button></main>"
        "<aside>Popular now</aside><footer>Imprint</footer></body></html>"
    )
    f = feats(page)
    assert f.main_text_length == len("Access Denied Nothing here for you.")
    assert f.text_length > f.main_text_length
    assert main_text(page) == "Access Denied Nothing here for you."


def test_own_text_leaves_out_boxes_named_for_cookies_and_for_the_frame() -> None:
    page = (
        "<div class='site-header'>Tidewater Supply <div>Free shipping over $50</div></div>"
        "<div id='content'><p>One line of the page.</p></div>"
        "<div id='cookie-banner'><div><div>We use cookies.</div><p>Choose.</p></div></div>"
        "<div class='page-footer'>Imprint and terms</div>"
    )
    assert main_text(page) == "One line of the page."
    assert "cookies" not in own_markup(page)


def test_a_box_that_is_never_closed_runs_to_the_end() -> None:
    page = "<p>Before.</p><div class='cookie-consent'><div>Inner</div>We use cookies. <p>After"
    assert main_text(page) == "Before."


def test_a_class_that_only_holds_the_word_inside_another_is_no_frame() -> None:
    # "subheader-title" and "footer-note" name parts of the page, not the site's frame.
    page = "<div class='subheader-title'>Kept one</div><div class='my-footer-note'>Kept two</div>"
    assert main_text(page) == "Kept one Kept two"


def test_only_the_first_named_boxes_are_taken_out() -> None:
    boxes = "".join(f"<div class='cookie-box'>box {n}</div>" for n in range(NAMED_BOXES + 3))
    text = main_text("<p>Page.</p>" + boxes)
    assert text.startswith("Page.")
    assert "box 0" not in text
    assert f"box {NAMED_BOXES - 1}" not in text
    assert f"box {NAMED_BOXES}" in text  # a page cannot make the guard remove boxes without end


def test_own_text_is_measured_once_and_only_when_asked() -> None:
    f = feats("<main><p>Some text of the page.</p><a href='/x'>A link</a></main>", own_text=False)
    assert (f.main_text_length, f.shown_window is None) == (None, False)
    measured = measure_own_text(f)
    assert (measured.main_text_length, measured.shown_window) == (22, None)
    measured.main_text_length = 7
    assert measure_own_text(measured).main_text_length == 7  # a second call changes nothing


def test_main_text_below_uses_text_length_for_a_fixture_without_own_text() -> None:
    fixture = Features(status=200, text_length=120)
    assert matches(fixture, {"main_text_below": 500})
    assert not matches(Features(status=200, text_length=900), {"main_text_below": 500})
    framed = Features(status=200, text_length=900, main_text_length=40)
    assert matches(framed, {"main_text_below": 500})


def test_main_text_below_never_matches_a_cut_or_undecoded_window() -> None:
    cut = Features(status=200, text_length=10, main_text_length=10, window_truncated=True)
    assert not matches(cut, {"main_text_below": 500})
    undecoded = Features(status=200, decode_error=True)
    assert not matches(undecoded, {"main_text_below": 500})


def test_main_regex_reads_the_page_without_its_frame() -> None:
    page = "<header>No products found in the menu</header><main><p>Bags of all kinds.</p></main>"
    assert not matches(feats(page, own_text=False), {"main_regex": "no products found"})
    assert matches(feats(page, own_text=False), {"body_regex": "no products found"})
    assert matches(feats(page, own_text=False), {"main_regex": "bags of all kinds"})
    # A fixture holds no page: the signal then reads its hand-written window.
    fixture = Features(status=200, body_window="<p>No products found</p>")
    assert matches(fixture, {"main_regex": "no products found"})


# --- consent box --------------------------------------------------------------------------------


def test_consent_only_needs_a_consent_box_and_nothing_else() -> None:
    wall = (
        "<header><a href='/'>Shop</a></header><div id='onetrust-consent-sdk'><h2>Twoja prywatność"
        "</h2><p>Wybierz, na co się zgadzasz, aby przejść dalej.</p><button>OK</button></div>"
    )
    assert feats(wall).consent_only is True
    with_page = wall + "<main><p>A product page with a price and a description.</p></main>"
    assert feats(with_page).consent_only is False
    links = "".join(f"<li><a href='/p/{n}'>Bag model {n}</a></li>" for n in range(6))
    links_only = f"{wall}<ul>{links}</ul>"
    assert feats(links_only).consent_only is False  # a listing of links is a page
    tiny_box = "<div class='cookie-bar'>Cookies. <a href='#'>OK</a></div>"
    assert feats(tiny_box).consent_only is False  # under 40 characters is a bar, not a wall
    assert matches(feats(wall, own_text=False), {"consent_only": True})
    assert matches(feats(with_page, own_text=False), {"consent_only": False})
    assert not matches(feats(with_page, own_text=False), {"consent_only": True})


# --- heading and headline -----------------------------------------------------------------------


def test_heading_is_the_first_h1_without_its_tags() -> None:
    first = "<h1 class='t'> Access <b>Denied</b>&nbsp;</h1><h1>Second</h1>"
    assert feats(first).heading == "Access Denied"
    assert feats("<p>No heading here.</p>").heading is None
    assert feats("<h1></h1><p>Text</p>").heading is None
    assert feats("<h1>Never closed, then text").heading == "Never closed, then text"
    assert len(feats("<h1>" + "word " * 100 + "</h1>").heading or "") == 200
    assert feats("<script>document.write('<h1>Fake</h1>')</script><h1>Real</h1>").heading == "Real"


def test_headline_parts_split_a_title_into_what_it_names() -> None:
    parts = headline_parts("Access Denied | Tidewater Supply", "Error: 403 \u2013 Forbidden")
    assert {"access denied", "tidewater supply", "error", "403", "forbidden"} <= parts
    assert "access denied | tidewater supply" in parts
    assert headline_parts(None, None) == frozenset()
    assert headline_parts("  ", "¿Eres un robot?") == frozenset({"eres un robot"})


def test_norm_phrase_ignores_case_spaces_and_edge_punctuation() -> None:
    assert norm_phrase("  Access   DENIED!!  ") == "access denied"
    assert norm_phrase("«Just a moment…»") == "just a moment"
    assert norm_phrase("STRASSE") == norm_phrase("Straße")
    assert norm_phrase("...") == ""


def test_headline_matches_a_whole_part_or_a_prefix_never_a_word_inside() -> None:
    sig = {"headline": ["access denied", "checking your browser*"]}
    assert matches(Features(status=200, title="Shop - Access Denied"), sig)
    assert matches(Features(status=200, heading="Checking your browser before you go on"), sig)
    assert not matches(Features(status=200, title="Access denied errors explained"), sig)
    assert not matches(Features(status=200, title="Why was my access denied"), sig)
    assert not matches(Features(status=200), sig)
    never_read = Features(status=200, title="Access Denied", body_seen=False)
    assert not matches(never_read, sig)


def test_a_leading_please_is_no_part_of_a_phrase() -> None:
    assert "verify you are human" in headline_parts("Please verify you are human", None)
    assert "bestätigen sie, dass sie ein mensch sind" in headline_parts(
        None, "Bitte bestätigen Sie, dass Sie ein Mensch sind."
    )
    assert "please" in headline_parts("Please", None)  # the word alone stays what it is
    assert headline_parts("Pleasevery", None) == frozenset({"pleasevery"})


def test_other_readings_of_a_title_that_looks_mis_decoded() -> None:
    wrong = "Доступ запрещён".encode("cp1251").decode("cp1252")
    assert "Доступ запрещён" in other_readings(wrong)
    as_latin1 = "アクセス拒否".encode("shift_jis").decode("latin-1")
    assert "アクセス拒否" in other_readings(as_latin1)
    assert other_readings("Access Denied") == []
    assert other_readings("Accès refusé") == []  # a few accents are no wrong encoding
    assert other_readings("Доступ запрещён") == []  # decoded right: does not fit one byte
    assert other_readings("") == []
    assert other_readings(None) == []


def test_a_body_in_an_encoding_nobody_declares_is_still_read() -> None:
    page = (
        "<html><head><title>統計</title></head><body><p>"
        + "統計の表です。" * 40
        + "</p></body></html>"
    )
    f = feats(page.encode("shift_jis"), headers={"content-type": "text/html"})
    assert f.decode_error is True  # neither UTF-8 nor cp1252
    assert f.body_window is not None
    assert f.text_length > 200
    assert "統計" in f.headline_alt
    # A good page in such an encoding keeps the label it had: unknown, not ok.
    assert (
        classify(
            status=200, headers={"content-type": "text/html"}, body=page.encode("shift_jis")
        ).label.value
        == "unknown"
    )
    # Bytes with a NUL are not text, and neither is a body whose type says so.
    assert feats(b"\x89PNG\x00\x81\x8d", headers={"content-type": "text/html"}).body_window is None
    assert feats(b"\x81\x8d\x8f", headers={"content-type": "image/png"}).body_window is None
    assert feats(b"\x81\x8d\x8f", headers={}).body_window == "\x81\x8d\x8f"


# --- captcha in a form --------------------------------------------------------------------------


def test_captcha_guards_form_needs_every_widget_in_a_form_with_a_field() -> None:
    field = "<form><input type='email' name='e'><div class='g-recaptcha'></div></form>"
    assert feats(field).captcha_guards_form is True
    no_field = "<form><div class='g-recaptcha'></div><button>Go</button></form>"
    assert feats(no_field).captcha_guards_form is False
    hidden_only = "<form><input type='hidden' name='t'><div class='h-captcha'></div></form>"
    assert feats(hidden_only).captcha_guards_form is False
    assert feats("<div class='cf-turnstile'></div>").captcha_guards_form is False
    assert feats(field + "<div class='g-recaptcha'></div>").captcha_guards_form is False
    assert feats("<form><textarea></textarea></form><p>No widget.</p>").captcha_guards_form is False
    assert matches(feats(field), {"captcha_guards_form": True})
    assert not matches(feats(field), {"captcha_guards_form": False})


# --- JSON ---------------------------------------------------------------------------------------

REPORTS_AN_ERROR = [
    {"error": "Forbidden"},
    {"error": {"code": 403, "message": "Access denied"}},
    {"errors": [{"message": "boom"}]},
    {"errors": [{"message": "boom"}], "data": None},
    {"errors": [{"message": "boom"}], "data": {}},
    {"success": False},
    {"ok": "false", "reason": "blocked"},
    {"status": "error", "message": "nope"},
    {"status": 429},
    {"statusCode": "503", "message": "Service Unavailable"},
    {"code": 401, "message": "Unauthorized"},
    {"fault": {"faultstring": "Rate limit quota violation"}},
    {"Error": True},
    {"error_code": 17, "error_message": "bad"},
]
REPORTS_NONE = [
    {"error": None, "items": [1]},
    {"error": "", "data": [1]},
    {"error": False, "errors": []},
    {"error": "none"},
    {"status": "ok", "code": 200, "message": "fine"},
    {"status": 200},
    {"status": True},
    {"success": True, "ok": True},
    {"data": {"items": [1]}, "errors": [{"message": "partial"}]},
    {"code": 404123, "message": "an article id, not a status"},
    {"code": 500, "message": "m", "a": 1, "b": 2, "c": 3, "d": 4, "e": 5},
    {"title": "Error budgets", "message": "about errors"},
    [{"error": "in a row of a list"}],
    "error",
    7,
]


@pytest.mark.parametrize("doc", REPORTS_AN_ERROR, ids=lambda d: json.dumps(d)[:50])
def test_json_error_reports(doc: object) -> None:
    assert json_error(doc) is not None


@pytest.mark.parametrize("doc", REPORTS_NONE, ids=lambda d: json.dumps(d)[:50])
def test_json_error_reports_none(doc: object) -> None:
    assert json_error(doc) is None


def test_json_error_text_is_short_lower_case_and_from_the_error_only() -> None:
    said = json_error(
        {"error": {"code": 403, "message": "Access DENIED", "x": {"a": {"b": {"c": {"d": "far"}}}}}}
    )  # fmt: skip
    assert said == "403 access denied"
    assert json_error({"success": False}) == "error"
    long = json_error({"error": [f"word{n}" for n in range(400)], "message": "x" * 500})
    assert long is not None
    assert len(long) <= 200
    assert json_error({"error": True, "user": {"password": "s3cret"}}) == "error"


EMPTY_LISTS = [
    {"data": [], "total": 0},
    {"results": [], "count": 0, "page": 3},
    {"data": {"products": [], "totalCount": 0}},
    {"hits": {"hits": [], "total": 0}},
    {"items": [], "meta": {"total": 0}},
]
NOT_EMPTY_LISTS = [
    [],
    {},
    {"data": []},
    {"data": [], "total": 14},
    {"data": [{"id": 1}], "total": 0},
    {"total": 0},
    {"items": [], "total": False},
    {"id": 5, "name": "Bag", "reviews": {"items": [], "total": 0}},
    {"data": None, "total": 0},
    "[]",
]


@pytest.mark.parametrize("doc", EMPTY_LISTS, ids=lambda d: json.dumps(d)[:50])
def test_json_empty(doc: object) -> None:
    assert json_empty(doc) is True


@pytest.mark.parametrize("doc", NOT_EMPTY_LISTS, ids=lambda d: json.dumps(d)[:50])
def test_json_not_judged_empty(doc: object) -> None:
    assert json_empty(doc) is False


def test_a_json_body_is_parsed_whatever_its_content_type_says() -> None:
    body = json.dumps({"error": "blocked"})
    assert feats(body).json_error == "blocked"
    assert (
        feats(body.encode(), headers={"content-type": "application/json"}).json_error == "blocked"
    )
    assert feats("\ufeff  " + body, headers={"content-type": "text/plain"}).json_error == "blocked"
    assert feats("{not json at all").json_error is None
    assert feats("<p>{}</p>").json_error is None
    assert feats("[" * 5000).json_error is None  # nested too deep to parse: not judged
    assert feats(json.dumps({"data": [], "total": 0})).json_empty is True


def test_json_signals() -> None:
    refused = feats(
        json.dumps({"error": "Forbidden"}), headers={"content-type": "application/json"}
    )
    assert matches(refused, {"json_error_regex": "forbidden"})
    assert not matches(refused, {"json_error_regex": "rate limit"})
    assert not matches(feats("{}"), {"json_error_regex": "forbidden"})
    empty = feats(json.dumps({"items": [], "count": 0}))
    assert matches(empty, {"json_empty": True})
    assert not matches(empty, {"json_empty": False})
    assert matches(refused, {"json_empty": False})


# --- bodies that stop before their end ------------------------------------------------------------

DOC = "<!doctype html><html><head><title>Bags</title></head><body>"
ROWS = "".join(f"<div class='item'><p>Bag number {n}</p></div>" for n in range(30))


def test_a_complete_document_is_not_cut() -> None:
    assert feats(DOC + f"<div class='grid'>{ROWS}</div></body></html>").cut_off is False
    assert feats(DOC + f"<div class='grid'>{ROWS}</div></body>").cut_off is False
    # Written without the optional closing tags: nothing that must be closed stays open.
    loose = "<!doctype html><title>t</title><p>One<p>Two<ul><li>a<li>b</ul><p>End"
    assert feats(loose).cut_off is False


@pytest.mark.parametrize(
    "body",
    [
        DOC + f"<div class='grid'>{ROWS}",  # a div still open
        DOC + "<table><tr><td>1</td></tr><tr><td>2",  # a table still open
        DOC + f"<div>{ROWS}</div><a href='/p/31' cla",  # inside a tag
        DOC + f"<div>{ROWS}</div><script>var rows = [1, 2, ",  # inside a script
        DOC + "<style>.a{color:red}.b{",  # inside a style
        "<html><body><main><p>text</p>",  # no doctype, the content type says HTML
    ],
    ids=[
        "open div",
        "open table",
        "inside a tag",
        "inside a script",
        "inside a style",
        "no doctype",
    ],
)
def test_an_html_document_that_stops_early_is_cut(body: str) -> None:
    assert feats(body).cut_off is True
    assert feats(body.encode()).cut_off is True
    assert matches(feats(body), {"cut_off": True})
    # A cut page under 2,048 bytes is also "empty", which goes first; neither is ok.
    assert classify(status=200, headers=HTML, body=body).label.value in ("error", "empty")


def test_what_is_never_judged_as_cut() -> None:
    cut = DOC + f"<div class='grid'>{ROWS}"
    assert feats(cut, status=204).cut_off is False
    assert feats(cut, status=304).cut_off is False
    assert feats("").cut_off is False
    assert feats(cut, headers={"content-type": "text/plain"}).cut_off is False
    assert feats(cut, headers={"content-type": "application/xml"}).cut_off is False
    # Without a content type only a doctype says "HTML".
    assert feats("<html><body><div>fragment", headers={}).cut_off is False
    assert feats(cut, headers={}).cut_off is True
    # A fragment an API returns is no document.
    assert feats("<div class='card'><p>fragment").cut_off is False
    # The text "a < b" is not an open tag.
    assert feats(DOC + "<p>1 < 2</p><p>a <").cut_off is False


def test_a_body_shorter_than_its_content_length_is_cut() -> None:
    body = b"<!doctype html><title>t</title><p>" + b"word " * 400
    assert feats(body, headers={**HTML, "Content-Length": str(len(body) + 5000)}).cut_off is True
    # Within the margin: a client that changed the body's encoding kept the old length.
    assert feats(body, headers={**HTML, "content-length": str(len(body) + 900)}).cut_off is False
    # A compressed body: the length counts the compressed bytes.
    gz = {**HTML, "content-length": str(len(body) + 5000), "content-encoding": "gzip"}
    assert feats(body, headers=gz).cut_off is False
    assert feats(body, headers={**HTML, "content-length": "many"}).cut_off is False
    assert feats(body, headers={**HTML, "content-length": str(len(body) - 50)}).cut_off is False
    # Decoded text: it has at most as many bytes in the encoding it came in as in UTF-8, so
    # a length that promises 5,000 more was not kept. UTF-16 is the one encoding with more.
    text = body.decode()
    assert feats(text, headers={**HTML, "content-length": str(len(body) + 5000)}).cut_off is True
    assert feats(text, headers={**HTML, "content-length": str(len(body) + 900)}).cut_off is False
    wide = {"content-type": "text/html; charset=utf-16", "content-length": str(len(body) * 2)}
    assert feats(text, headers=wide).cut_off is False


def test_the_first_part_of_a_body_has_no_end_to_read() -> None:
    part = (DOC + f"<div class='grid'>{ROWS}").encode()
    assert feats(part, total_bytes=len(part) * 3).cut_off is False


def test_json_that_stops_early_is_cut() -> None:
    api = {"content-type": "application/json"}
    whole = json.dumps({"items": [{"id": n} for n in range(50)]})
    assert feats(whole, headers=api).cut_off is False
    assert feats(whole[:200], headers=api).cut_off is True
    assert feats(whole[:200].encode(), headers=api).cut_off is True
    assert feats("plain words", headers=api).cut_off is False
    assert feats(whole + " \n", headers=api).cut_off is False


def test_a_long_page_is_read_to_its_end_for_open_elements() -> None:
    long = DOC + "<div class='grid'>" + ROWS * 80  # about 180 KB, beyond the window
    assert feats(long).cut_off is True
    assert feats(long.encode()).cut_off is True
    assert feats(long + "</div></body></html>").cut_off is False
    assert feats(long + "</div>").cut_off is False
    assert matches(feats(long), {"cut_off": True})
    assert matches(feats(long + "</div></body></html>"), {"cut_off": False})
    assert not matches(feats(long), {"cut_off": False})


def test_a_very_long_page_is_judged_by_its_end_only(monkeypatch: pytest.MonkeyPatch) -> None:
    from scrapewatch.guard import features as mod

    monkeypatch.setattr(mod, "COUNT_MAX_BYTES", 1000)
    long = DOC + "<div class='grid'>" + ROWS * 80
    assert feats(long).cut_off is False  # too long to count its elements
    assert feats(long + "<a hre").cut_off is True  # its end still shows a tag cut in two


# --- reading on -----------------------------------------------------------------------------------


def test_the_guard_reads_on_when_the_first_window_holds_no_text() -> None:
    script = "<script>" + "var a = 1;" * 9000 + "</script>"  # 90 KB before any text
    page = (
        f"<html><head><title>Shop</title>{script}</head><body><h1>Access Denied</h1></body></html>"
    )
    seen = feats(page)
    assert seen.heading == "Access Denied"
    assert not seen.window_truncated
    assert classify(status=200, headers=HTML, body=page).label.value == "block"
    first_window_only = feats(page, read_on=False)
    assert first_window_only.heading is None
    assert first_window_only.window_truncated


def test_reading_on_stops_at_four_windows() -> None:
    script = "<script>" + "var a = 1;" * 40000 + "</script>"  # 400 KB before any text
    page = (
        f"<html><head><title>Shop</title>{script}</head><body><h1>Access Denied</h1></body></html>"
    )
    seen = feats(page)
    assert seen.heading is None
    assert seen.window_truncated
    assert len(seen.body_window or "") == 4 * 65536
    assert classify(status=200, headers=HTML, body=page).label.value == "ok"  # a known limit


def test_a_page_with_text_in_its_first_window_is_not_read_twice() -> None:
    page = "<p>" + "plain words " * 9000 + "</p>"
    assert len(feats(page).body_window or "") == 65536


# --- country, language, currency --------------------------------------------------------------

MOVED = [
    ("https://shop.test/en-us/c/bags", "https://shop.test/de-de/c/bags"),
    ("https://shop.test/en_US/c/bags", "https://shop.test/fr-fr/c/sacs"),
    ("https://shop.test/en/c/bags", "https://shop.test/de/c/bags/"),
    ("https://us.shop.test/c/bags", "https://de.shop.test/c/bags"),
    ("https://shop.test/c/bags?currency=USD", "https://shop.test/c/bags?currency=eur"),
    ("https://shop.test/c/bags?page=2&country=US", "https://shop.test/c/bags?country=GB&page=2"),
]
NOT_MOVED = [
    ("https://shop.test/c/bags", "https://shop.test/en-us/c/bags"),
    ("https://shop.test/en-us/c/bags", "https://shop.test/en-us/c/bags/"),
    ("https://shop.test/en-us/c/bags", "https://shop.test/EN_US/c/bags"),
    ("https://shop.test/en/c/bags", "https://shop.test/de/something/else"),
    ("https://shop.test/go/c/bags", "https://shop.test/c/bags"),
    ("https://www.shop.test/c/bags", "https://m.shop.test/c/bags"),
    ("https://us.test/c/bags", "https://de.test/c/bags"),
    ("https://shop.test/c/bags?currency=USD", "https://shop.test/c/bags?currency=usd&x=1"),
    ("https://shop.test/c/bags?currency=USD", "https://shop.test/c/bags"),
    ("https://shop.test/c/bags", None),
    (None, "https://shop.test/de-de/c/bags"),
    ("https://shop.test/en-us/", "http://[half/de-de/"),
]


@pytest.mark.parametrize(("asked", "got"), MOVED)
def test_locale_changed(asked: str, got: str) -> None:
    assert locale_changed(asked, got)
    moved = Features(status=200, request_url=asked, final_url=got)
    assert matches(moved, {"locale_changed": True})
    assert not matches(moved, {"locale_changed": False})


@pytest.mark.parametrize(("asked", "got"), NOT_MOVED)
def test_locale_not_changed(asked: str | None, got: str | None) -> None:
    assert locale_changed(asked, got) is None
    same = Features(status=200, request_url=asked, final_url=got)
    assert not matches(same, {"locale_changed": True})
    assert matches(same, {"locale_changed": False})


# --- status classes --------------------------------------------------------------------------


def test_status_between_and_status_not() -> None:
    assert matches(Features(status=204), {"status_between": [200, 299]})
    assert not matches(Features(status=301), {"status_between": [200, 299]})
    assert not matches(Features(status=None), {"status_between": [200, 299]})
    assert matches(Features(status=200), {"status_not": [404, 410]})
    assert not matches(Features(status=410), {"status_not": [404, 410]})
    assert not matches(Features(status=None), {"status_not": [404, 410]})


@pytest.mark.parametrize(
    "status", [400, 402, 405, 418, 422, 451, 499, 500, 505, 520, 599, 600, 99, 0, 999]
)
def test_no_error_status_is_ok(status: int) -> None:
    page = (
        "<html><title>Bags</title><body><p>" + "A long page of text. " * 300 + "</p></body></html>"
    )
    assert classify(status=status, headers=HTML, body=page).label.value != "ok"


@pytest.mark.parametrize("status", [200, 201, 203, 206, 404, 410])
def test_these_statuses_alone_say_nothing(status: int) -> None:
    page = (
        "<html><title>Bags</title><body><p>" + "A long page of text. " * 300 + "</p></body></html>"
    )
    assert classify(status=status, headers=HTML, body=page).label.value == "ok"


# --- the loader ------------------------------------------------------------------------------


def _rules_file(tmp_path: Any, signal: str) -> Any:
    path = tmp_path / "rules.yml"
    path.write_text(
        "schema_version: 1\nrules_version: 't'\nrules:\n  - id: t.block\n    label: block\n"
        f"    confidence: 0.5\n    any:\n      - all:\n          - {signal}\n",
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize(
    ("signal", "problem"),
    [
        ("status_between: [500, 400]", "status_between needs [low, high]"),
        ("status_between: [500]", "status_between needs [low, high]"),
        ("headline: []", "headline needs phrases"),
        ("headline: ['ok', '...']", "headline needs phrases"),
        (f"headline: ['{'x' * (PHRASE_MAX + 1)}']", "headline needs phrases"),
        ("main_regex: '(a+)+'", "nested or adjacent"),
        ("json_error_regex: '('", "does not compile"),
    ],
)
def test_the_loader_rejects_a_bad_new_signal(tmp_path: Any, signal: str, problem: str) -> None:
    problems = validate_rules_file(_rules_file(tmp_path, signal))
    assert problems
    assert problem in problems[0]


def test_the_loader_takes_the_new_signals(tmp_path: Any) -> None:
    for signal in (
        "status_between: [200, 299]",
        "status_not: [404, 410]",
        "headline: ['access denied', 'checking your browser*']",
        "main_text_below: 500",
        "main_regex: 'no products'",
        "captcha_guards_form: false",
        "consent_only: true",
        "json_error_regex: 'forbidden'",
        "json_empty: true",
        "cut_off: true",
        "locale_changed: true",
    ):
        assert validate_rules_file(_rules_file(tmp_path, signal)) == []


def test_bundled_phrases_are_cached_and_split() -> None:
    rules = bundled_rules()
    exact, starts = rules.phrases(["Access Denied", "checking your browser*"])
    assert exact == frozenset({"access denied"})
    assert starts == ("checking your browser",)
    assert rules.phrases(["Access Denied", "checking your browser*"]) is rules.phrases(
        ["Access Denied", "checking your browser*"]
    )
