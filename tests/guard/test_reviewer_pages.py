"""Pages the fresh reviewer got an "ok" for (docs/reviews/ok-truth-1223.md, "The gate").

One test per cause. Every body here is hand-written and every host is a reserved one.
"""

from __future__ import annotations

import json

import pytest

import scrapewatch
from scrapewatch.guard.classify import classify
from scrapewatch.guard.features import extract_features
from scrapewatch.models import GuardResult, ResourceType

HTML = {"content-type": "text/html; charset=utf-8"}
JSON = {"content-type": "application/json"}
URL = "https://shop.test/c/shoes?page=2"
DENIED = "<html><head><title>Access Denied</title></head><body><h1>Access Denied</h1></body></html>"


def frame(inner: str, title: str = "Shoes | Shop") -> str:
    nav = "".join(f"<a href='/c/{i}'>Category {i}</a>" for i in range(30))
    return (
        f"<!doctype html><html lang='en'><head><title>{title}</title></head><body>"
        f"<header><a href='/'>Shop</a></header><nav>{nav}</nav><main>{inner}</main>"
        f"<footer>{'Shop Ltd. Terms. Privacy. Help. ' * 20}</footer></body></html>"
    )


CARDS = "".join(
    f"<div class='card'><a href='/p/{i}'>Shoe {i} with a long name</a><span>£{20 + i}.00</span>"
    f"<p>Leather upper, rubber sole, sizes 36 to 47, in stock.</p></div>"
    for i in range(40)
)
GOOD = frame(CARDS)


def label(**kw: object) -> GuardResult:
    kw.setdefault("status", 200)
    kw.setdefault("headers", HTML)
    kw.setdefault("url", URL)
    return classify(**kw)  # type: ignore[arg-type]


def test_the_good_page_is_ok() -> None:
    assert label(body=GOOD).label.value == "ok"


# --- redirects nobody followed, and where a followed one ended ---------------------------------


@pytest.mark.parametrize(
    ("location", "rule"),
    [
        ("/captcha?next=/c/shoes", "generic.redirect.block"),
        ("https://shop.test/blocked.html", "generic.redirect.block"),
        ("/access-denied", "generic.redirect.block"),
        ("/account/login?return=%2Fc%2Fshoes", "generic.redirect.login"),
    ],
)
def test_a_302_nobody_followed_is_judged_by_where_it_points(location: str, rule: str) -> None:
    got = label(status=302, headers={"location": location}, body=b"")
    assert (got.label.value, got.rule_id) == ("redirect", rule)


def test_a_302_to_another_page_of_the_shop_is_ok() -> None:
    assert label(status=302, headers={"location": "/c/shoes/?page=2"}, body=b"").label.value == "ok"
    assert label(status=301, headers={"location": "/c/trainers"}, body=b"").label.value == "ok"
    assert label(status=302, headers={}, body=b"").label.value == "ok"  # no Location at all
    assert label(status=302, headers={"location": None}, body=b"").label.value == "ok"


@pytest.mark.parametrize("path", ["/captcha?r=%2Fc%2Fshoes", "/blocked.html", "/bot-check/"])
def test_a_good_looking_page_answered_from_a_block_path_is_a_redirect(path: str) -> None:
    got = label(body=GOOD, final_url=f"https://shop.test{path}")
    assert (got.label.value, got.rule_id) == ("redirect", "generic.redirect.block")


def test_a_product_whose_address_holds_a_login_word_is_ok() -> None:
    there = "https://shop.test/p/signing-day-jersey-123"
    assert label(body=GOOD, url="https://shop.test/p/123", final_url=there).label.value == "ok"
    blocked = "https://shop.test/p/blocked-drain-cleaner-9"
    assert label(body=GOOD, url="https://shop.test/p/9", final_url=blocked).label.value == "ok"


def test_the_front_page_under_its_file_name_is_the_front_page() -> None:
    asked = "https://shop.test/index.html"
    assert label(body=GOOD, url=asked, final_url="https://shop.test/").label.value == "ok"
    # A product page that ends on the front page is still a redirect home.
    got = label(body=GOOD, url="https://shop.test/p/123", final_url="https://shop.test/")
    assert got.rule_id == "generic.redirect.home"


@pytest.mark.parametrize(
    "meta",
    [
        "<meta http-equiv='refresh' content='1; url=/login'>",
        "<meta http-equiv='refresh' content='0;/login'>",
        '<meta http-equiv="refresh" content="3;URL=\'https://shop.test/sorry\'">',
    ],
)
def test_a_meta_refresh_with_a_short_delay_or_without_url_is_a_redirect(meta: str) -> None:
    got = label(body=f"<html><head>{meta}</head><body><p>Redirecting.</p></body></html>")
    assert (got.label.value, got.rule_id) == ("redirect", "generic.redirect.meta_refresh")


def test_a_page_that_reloads_itself_is_no_redirect() -> None:
    page = GOOD.replace("<head>", "<head><meta http-equiv='refresh' content='300'>")
    assert label(body=page).label.value == "ok"


# --- no body, a wrong content type, a body that is no bytes ------------------------------------


@pytest.mark.parametrize("headers", [{}, JSON, HTML])
def test_status_200_and_no_byte_of_body_is_empty(headers: dict[str, str]) -> None:
    for body in (b"", ""):
        got = label(headers=headers, body=body)
        assert (got.label.value, got.rule_id) == ("empty", "generic.empty.no_body")


def test_a_body_that_was_never_handed_over_says_nothing() -> None:
    assert label(headers={}, body=None).label.value == "ok"
    assert label(status=204, headers={}, body=b"").label.value == "ok"
    assert label(status=304, headers={}, body=b"").label.value == "ok"


def test_in_a_run_only_a_page_that_was_asked_for_is_empty() -> None:
    with scrapewatch.watch("nobody") as w:
        page = w.record_response(URL, status=200, headers={}, body=b"")
        beacon = w.record_response(
            "https://shop.test/api/seen",
            status=200,
            headers={},
            body=b"",
            resource_type=ResourceType.XHR,
        )
        posted = w.record_response(URL, method="POST", status=200, headers={}, body=b"")
    assert page is not None
    assert page.guard.label.value == "empty"
    assert beacon is not None
    assert beacon.guard.label.value == "ok"
    assert posted is not None
    assert posted.guard.label.value == "ok"


@pytest.mark.parametrize(
    "headers",
    [
        {"content-type": "application/octet-stream"},
        {"content-type": None},
        {"content-type": "application/json"},
        {"content-type": "image/png"},
    ],
)
def test_a_refusal_page_is_one_whatever_its_content_type_says(headers: dict[str, str]) -> None:
    got = label(headers=headers, body=DENIED)
    assert (got.label.value, got.rule_id) == ("block", "generic.block.notice")


def test_a_download_that_is_no_html_is_not_read_as_a_page() -> None:
    binary = {"content-type": "application/octet-stream"}
    assert label(headers=binary, body=b"PK\x03\x04" + b"Access Denied " * 50).label.value == "ok"
    feats = extract_features(
        status=200, headers=binary, body=b"%PDF-1.7 ...", request_url=URL, final_url=None
    )
    assert feats.sniffed_html is False
    assert feats.body_window is None


@pytest.mark.parametrize("kind", [bytearray, memoryview])
def test_a_body_in_a_buffer_is_read_like_bytes(kind: type) -> None:
    got = label(status=403, body=kind(b"<html><body>Forbidden</body></html>"))
    assert got.label.value == "block"
    assert label(body=kind(GOOD.encode())).label.value == "ok"


def test_the_one_line_a_client_that_is_no_browser_gets() -> None:
    got = label(headers={"content-type": "text/plain"}, body="error code: 1020")
    assert (got.label.value, got.rule_id) == ("block", "cloudflare.block")
    quoted = frame(CARDS + "<p>Our old site answered with error code: 1020 for a while.</p>")
    assert label(body=quoted).label.value == "ok"


@pytest.mark.parametrize("status", [-1, -500, 0, 100000, 2147483647])
def test_a_status_that_is_no_http_status_is_not_ok(status: int) -> None:
    got = label(status=status, body=b"")
    assert (got.label.value, got.rule_id) == ("error_page", "generic.error_page.status")


# --- JSON that reports a refusal without the word "error" --------------------------------------


@pytest.mark.parametrize(
    ("body", "want"),
    [
        ('{"success": 0, "message": "Access denied"}', "block"),
        ('{"message": "Forbidden"}', "block"),
        ('{"detail": "Request was throttled. Expected available in 60 seconds."}', "rate_limit"),
        ('{"captcha": "required", "url": "/captcha"}', "block"),
        ('{"errors":[{"message":"Forbidden"}],"data":{"products":null}}', "block"),
        ('{"error":"forbidden","trace":"' + "x" * 70000 + '"}', "block"),
    ],
)
def test_json_that_refuses_is_not_ok(body: str, want: str) -> None:
    assert label(headers=JSON, body=body).label.value == want


@pytest.mark.parametrize(
    "doc",
    [
        {"sensor": "t1", "value": 21.4, "error": 0.2},
        {"job": "export-17", "status": "failed", "rows": 0, "owner": "ana", "queue": "night"},
        {"success": 0, "failed": 3, "skipped": 1},
        {"message": "Welcome back, Ana", "unread": 4},
        {"data": {"products": [{"id": 1}]}, "errors": [{"message": "one field is slow"}]},
        {"items": [{"id": n, "captcha_solved": False} for n in range(5)], "total": 5},
        {"detail": "A long sleeved shirt in blue cotton.", "id": 7, "price": 19.9},
    ],
)
def test_json_data_that_only_sounds_like_an_error_is_ok(doc: dict[str, object]) -> None:
    assert label(headers=JSON, body=json.dumps(doc)).label.value == "ok"


def test_json_cut_right_after_an_object_is_incomplete() -> None:
    whole = json.dumps({"items": [{"id": n, "name": f"Shoe {n}"} for n in range(300)]})
    cut = whole[: whole.index('"id": 150') - 3]  # ends with "}," of item 149, then nothing
    assert cut.rstrip(", ").endswith("}")
    got = label(headers=JSON, body=cut.rstrip(", "))
    assert (got.label.value, got.rule_id) == ("error", "generic.error.incomplete")
    assert label(headers=JSON, body=whole).label.value == "ok"
    lines = "\n".join(json.dumps({"id": n}) for n in range(50))  # one document a line: whole
    assert label(headers={"content-type": "application/x-ndjson"}, body=lines).label.value == "ok"


def test_decoded_text_far_shorter_than_its_content_length_is_cut() -> None:
    page = frame(CARDS * 6)
    headers = {**HTML, "content-length": str(len(page.encode()))}
    assert label(headers=headers, body=page).label.value == "ok"
    feats = extract_features(
        status=200, headers=headers, body=page[:-20000], request_url=URL, final_url=None
    )
    assert feats.cut_off is True


# --- encodings, hidden fields, noscript ---------------------------------------------------------


def test_a_utf8_notice_under_a_wrong_charset_header_is_read_as_utf8() -> None:
    page = frame("<h1>Доступ запрещён</h1><p>Попробуйте позже.</p>", title="Доступ запрещён")
    wrong = {"content-type": "text/html; charset=ISO-8859-1"}
    got = label(headers=wrong, body=page.encode("utf-8"))
    assert (got.label.value, got.rule_id) == ("block", "generic.block.notice")
    # Text that really is in the declared encoding still reads as that.
    latin = frame("<h1>Accès refusé</h1><p>Réessayez plus tard.</p>", title="Accès refusé")
    assert label(headers=wrong, body=latin.encode("iso-8859-1")).label.value == "block"


def test_a_captcha_in_a_form_whose_only_field_is_hidden_is_a_captcha() -> None:
    form = (
        "<form action='/verify' method='post'><input name='website' style='display:none'>"
        "<input type='text' name='hp' hidden><div class='g-recaptcha' data-sitekey='x'></div>"
        "<script src='//www.google.com/recaptcha/api.js'></script>"
        "<button>Continue</button></form>"
    )
    assert label(body=frame("<h1>One more step</h1>" + form)).label.value == "captcha"
    # The same widget beside a field a visitor fills in guards a form: the page is the page.
    contact = form.replace("style='display:none'", "placeholder='Your email'")
    assert label(body=frame(CARDS + contact)).label.value == "ok"


def test_text_inside_noscript_is_not_text_the_page_shows() -> None:
    wall = (
        "<!doctype html><html><head><title>Shop</title></head><body>"
        "<div class='cf-turnstile' data-sitekey='x'></div>"
        "<script src='//challenges.cloudflare.com/turnstile/v0/api.js'></script>"
        f"<noscript>{'<p>Please enable JavaScript to view this shop and its offers.</p>' * 30}"
        "</noscript></body></html>"
    )
    assert label(body=wall).label.value == "captcha"


# --- the same page, shorter and longer than the window ------------------------------------------

NOTE = (
    "<p>You don't have permission to access this page on this server. Your request was refused "
    "because it looks automated. If you believe this is a mistake, please contact the site owner "
    "and include the reference number shown below so that we can look into it. Reference "
    "18.2f4a1c17.1766512345.</p>"
)


@pytest.mark.parametrize("padding", [1000, 60000, 70000, 200000])
def test_a_block_page_is_one_whatever_script_follows_it(padding: int) -> None:
    page = (
        "<!doctype html><html><head><title>Access Denied</title></head><body>"
        f"<h1>Access Denied</h1>{NOTE}<script>var d='{'x' * padding}';</script></body></html>"
    )
    got = label(body=page)
    assert (got.label.value, got.rule_id) == ("block", "generic.block.notice")
    with scrapewatch.watch("long") as w:
        ev = w.record_response(URL, status=200, headers=HTML, body=page)
    assert ev is not None
    assert ev.guard.label.value == "block"


def test_a_long_good_page_is_not_read_twice_into_a_fault() -> None:
    long_page = frame(CARDS * 40)
    assert len(long_page) > 200_000
    assert label(body=long_page).label.value == "ok"


def test_a_bare_block_page_may_explain_itself_in_two_paragraphs() -> None:
    long_note = (
        "<p>This website is using a security service to protect itself from online attacks. "
        "The action you just performed triggered the security solution. There are several "
        "actions that could trigger this block including submitting a certain word or phrase, "
        "a SQL command or malformed data.</p><p>You can email the site owner to let them know "
        "you were blocked. Please include what you were doing when this page came up and the "
        "reference number found at the bottom of this page. " + "We are sorry for this. " * 8
    )
    page = (
        "<!doctype html><html><head><title>Access Denied</title></head><body>"
        f"<h1>Access Denied</h1>{long_note}</p></body></html>"
    )
    got = label(body=page)
    assert (got.label.value, got.rule_id) == ("block", "generic.block.notice")
    # A listing that only carries the words in its title has a frame and far more text.
    assert label(body=frame(CARDS, title="Access Denied | Shop")).label.value == "ok"


def test_an_empty_cart_badge_beside_a_full_listing_is_no_empty_page() -> None:
    badge = "<div class='mini-cart'><span>0 items</span></div>"
    assert label(body=frame(badge + CARDS)).label.value == "ok"
