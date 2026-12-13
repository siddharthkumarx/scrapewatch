"""Vendor refusal pages sent with a success status (audit of 2026-12-11, finding W-01).

The seven pages below are the audit's repro cases, copied as they were written. The success-
status groups of rules 2026.12.3 were written with these pages in view, so passing here shows
only that each group catches the pages it was written for, not how often such pages are caught
on real sites. That number comes from battle runs the rules were not written from (docs/battle.md).
"""

from __future__ import annotations

import pytest

from scrapewatch.guard.classify import classify

HTML = {"content-type": "text/html; charset=utf-8"}
PAD = "<style>" + ".a{color:#000}" * 300 + "</style>"  # 4 KB of inline CSS, no visible text
ARTICLE = "<p>" + "Plain article text for a reader. " * 250 + "</p>"  # about 8 KB of text
REFUSED = {"block", "challenge", "captcha"}

AUDIT_PAGES = [
    (
        "cloudflare interstitial",
        {**HTML, "server": "cloudflare"},
        f"<html><head><title>Just a moment...</title>{PAD}</head>"
        "<body><div id='cf-chl-widget'></div></body></html>",
        "cloudflare.challenge",
    ),
    (
        "akamai access denied",
        {**HTML, "server": "AkamaiGHost"},
        f"<html><head><title>Access Denied</title>{PAD}</head>"
        "<body><h1>Access Denied</h1>Reference #18.9f errors.edgesuite.net</body></html>",
        "akamai.block",
    ),
    (
        "datadome captcha",
        HTML,
        f"<html><head><title>shop.test</title>{PAD}</head>"
        "<body><script src='//ct.captcha-delivery.com/c.js'></script></body></html>",
        "datadome.captcha",
    ),
    (
        "human block",
        HTML,
        f"<html><head><title>Access to this page has been denied</title>{PAD}</head>"
        "<body><script>window._pxAppId='PX1'</script></body></html>",
        "human.block",
    ),
    (
        "turnstile on a cloudflare page",
        {**HTML, "server": "cloudflare"},
        f"<html><head><title>Verify you are human</title>{PAD}</head><body><p>"
        + "Checking. " * 200
        + "</p><div class='cf-turnstile'></div></body></html>",
        "cloudflare.turnstile",
    ),
    (
        "request rejected page in a site template",
        HTML,
        f"<html><head><title>Request Rejected</title>{PAD}</head><body>The requested URL was "
        "rejected. Please consult with your administrator.<br>Your support ID is: 1234567890"
        "</body></html>",
        "f5.block",
    ),
    (
        "pardon our interruption",
        HTML,
        f"<html><head><title>Pardon Our Interruption</title>{PAD}</head><body><h1>Pardon Our "
        "Interruption</h1><p>As you were browsing something about your browser made us think "
        "you were a bot.</p></body></html>",
        "imperva.block",
    ),
]


def _classify(body: str, headers: dict[str, str], status: int) -> tuple[str, str | None]:
    result = classify(status=status, headers=headers, body=body, url="https://shop.test/p/1")
    return result.label.value, result.rule_id


@pytest.mark.parametrize(("name", "headers", "body", "rule"), AUDIT_PAGES)
def test_audit_refusal_pages_are_caught_with_http_200(
    name: str, headers: dict[str, str], body: str, rule: str
) -> None:
    assert _classify(body, headers, 403)[0] in REFUSED  # control: caught at 403
    label, rule_id = _classify(body, headers, 200)
    assert label in REFUSED, f"{name}: labelled {label!r} at HTTP 200"
    assert rule_id == rule


@pytest.mark.parametrize("status", [404, 410])
@pytest.mark.parametrize(("name", "headers", "body", "rule"), AUDIT_PAGES)
def test_the_success_status_groups_do_not_reach_not_found_pages(
    status: int, name: str, headers: dict[str, str], body: str, rule: str
) -> None:
    # A site's own not-found page can carry the same vendor script or words.
    assert _classify(body, headers, status)[0] not in REFUSED, name


# The same vendor words on normal pages with much visible text stay ok at HTTP 200.
NORMAL_PAGES = [
    (
        "an article about cloudflare challenges",
        {**HTML, "server": "cloudflare"},
        "<html><head><title>Just a moment: how browser checks work</title></head><body>"
        "<p>Pages with cf-chl in their markup are interstitials.</p>" + ARTICLE + "</body></html>",
    ),
    (
        "an article that quotes an akamai reference",
        {**HTML, "server": "AkamaiGHost"},
        "<html><head><title>Access Denied</title></head><body><p>A reference such as "
        "errors.edgesuite.net names the edge server.</p>" + ARTICLE + "</body></html>",
    ),
    (
        "a shop page that loads datadome's tag",
        HTML,
        "<html><head><title>Shop</title><script src='//js.datadome.co/tags.js'></script>"
        "</head><body>" + ARTICLE + "</body></html>",
    ),
    (
        "a page with the perimeterx app id",
        HTML,
        "<html><head><title>Shop</title><script>window._pxAppId='PX1'</script></head><body>"
        + ARTICLE
        + "</body></html>",
    ),
    (
        "a contact form with turnstile",
        {**HTML, "server": "cloudflare"},
        "<html><head><title>Contact us</title></head><body>" + ARTICLE + "<form><div "
        "class='cf-turnstile'></div></form></body></html>",
    ),
    (
        "a forum post quoting an f5 block page",
        HTML,
        "<html><head><title>Why do I see this?</title></head><body><p>The message says: the "
        "requested URL was rejected.</p>" + ARTICLE + "</body></html>",
    ),
    (
        "a blog post titled pardon our interruption",
        HTML,
        "<html><head><title>Pardon our interruption: site news</title></head><body>"
        + ARTICLE
        + "</body></html>",
    ),
]


@pytest.mark.parametrize(("name", "headers", "body"), NORMAL_PAGES)
def test_vendor_words_on_a_normal_page_stay_ok(
    name: str, headers: dict[str, str], body: str
) -> None:
    assert _classify(body, headers, 200)[0] == "ok", name
