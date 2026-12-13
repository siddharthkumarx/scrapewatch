"""Error statuses, redirects and soft-404 or empty-listing text: the 11 Dec audit's cases.

W-11: a client or server error status no rule explained was labelled ``ok``, and a run of
nothing but such responses passed. W-12: an https upgrade or a trailing slash on a path with
``login`` or ``consent`` in it was a redirect. W-13: an article titled "How to fix error 404"
was a soft 404, and prose that starts "No evidence found" an empty listing. Rules 2026.12.4
were changed with these cases in view; the pages here are the audit's, so passing shows that
the rules handle these pages, not how often such pages occur.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import scrapewatch
from scrapewatch.guard.classify import classify, moved_away

HTML = {"content-type": "text/html; charset=utf-8"}
ARTICLE = "<p>" + "Plain article text for a reader. " * 250 + "</p>"  # about 8 KB of text
PAD = "<style>" + ".a{color:#000}" * 300 + "</style>"  # 4 KB of inline CSS, no visible text
NAV = "<nav>" + "<a href=/x>Section link</a> " * 20 + "</nav>"


def label(
    body: str, *, status: int = 200, url: str = "https://shop.test/p/1", final: str | None = None
) -> str:
    return classify(status=status, headers=HTML, body=body, url=url, final_url=final).label.value


@pytest.mark.parametrize("status", [400, 407, 451, 520, 522, 524, 530, 999])
def test_error_statuses_are_not_ok(status: int) -> None:
    body = "<html><head><title>Error</title></head><body>" + "Request failed. " * 200
    assert label(body + "</body></html>", status=status) != "ok"


@pytest.mark.parametrize("status", [404, 410])
def test_an_honest_not_found_stays_ok(status: int) -> None:
    body = f"<html><head><title>Gone</title></head><body>{ARTICLE}</body></html>"
    assert label(body, status=status) == "ok"


def test_a_run_of_only_http_errors_does_not_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    body = "<html><body>" + "Request failed. " * 200 + "</body></html>"
    with scrapewatch.watch("errors") as w:
        for i in range(50):
            status = (520, 400, 451)[i % 3]
            w.record_response(f"https://shop.test/p/{i}", status=status, headers=HTML, body=body)
    assert w.verdict.status.value == "hold", w.run.counts.by_label


@pytest.mark.parametrize(
    ("url", "final"),
    [
        ("http://blog.test/login-page-design-tips", "https://blog.test/login-page-design-tips"),
        ("https://blog.test/signin-sheet-templates", "https://blog.test/signin-sheet-templates/"),
        ("http://docs.test/guide/auth/overview", "https://docs.test/guide/auth/overview"),
        ("https://shop.test/products?currency=EUR", "https://shop.test/products/?currency=EUR"),
        ("http://law.test/topics/consent", "https://law.test/topics/consent"),
    ],
)
def test_https_upgrade_or_trailing_slash_is_not_a_redirect_away(url: str, final: str) -> None:
    body = f"<html><head><title>Guide</title></head><body>{ARTICLE}</body></html>"
    assert label(body, url=url, final=final) == "ok"


@pytest.mark.parametrize(
    ("url", "final"),
    [
        ("https://shop.test/p/1", "https://shop.test/account/login?next=/p/1"),
        ("https://shop.test/p/1", "https://shop.test/p/1?currency=EUR"),
        ("https://shop.test/p/1", "https://consent.shop.test/?continue=/p/1"),
    ],
)
def test_a_real_redirect_away_is_still_one(url: str, final: str) -> None:
    body = f"<html><head><title>Shop</title></head><body>{ARTICLE}</body></html>"
    assert label(body, url=url, final=final) == "redirect"


def test_moved_away_compares_host_port_path_and_query() -> None:
    assert not moved_away("http://a.test/x", "https://a.test/x/")
    assert not moved_away("https://A.test:443/x", "https://a.test/x")
    assert moved_away("https://a.test/x", "https://b.test/x")
    assert moved_away("https://a.test/x", "https://a.test/y")
    assert moved_away("https://a.test/x", "https://a.test/x?b=1")
    assert moved_away("https://a.test:8080/x", "https://a.test/x")
    assert moved_away(None, "https://a.test/x")
    assert not moved_away("https://a.test/x", None)
    assert moved_away("https://a.test/x", "https://[::1/x")  # unreadable: treat as moved


@pytest.mark.parametrize(
    "title",
    [
        "How to fix error 404 in nginx",
        "404 Page Design Inspiration",
        "The Lost and Not Found Club",
        "File not found - a game review",
    ],
)
def test_article_titles_are_not_soft_404s(title: str) -> None:
    assert label(f"<html><head><title>{title}</title></head><body>{ARTICLE}</body></html>") == "ok"


@pytest.mark.parametrize(
    "title",
    [
        "404",
        "Error 404",
        "404 Not Found",
        "404 - Page not found",
        "Page not found | Example Shop",
        "Example Shop - Not Found",
        "Oops! Page not found",
        "Example Shop | 404",
        "This page doesn't exist - Example Shop",
    ],
)
def test_soft_404_titles_on_a_long_page(title: str) -> None:
    body = f"<html><head><title>{title}</title></head><body>{ARTICLE}</body></html>"
    assert label(body) == "error_page"


def test_a_title_with_the_words_still_counts_on_a_short_page() -> None:
    body = "<html><head><title>File not found - Example</title></head><body>Gone.</body></html>"
    assert label(body + PAD) == "error_page"


def test_prose_that_starts_with_no_x_found_is_not_an_empty_listing() -> None:
    body = (
        "<html><head><title>Court news</title></head><body><article><h1>Ruling</h1>"
        "<p>No evidence found of wrongdoing, the court said on Monday.</p>"
        + "<p>The panel met for three days and heard nine witnesses.</p>" * 20
        + "</article></body></html>"
    )
    assert label(body) == "ok"


@pytest.mark.parametrize(
    "sentence",
    [
        "No products found",
        "No search results found",
        "There are no items in the list",
        "Sorry, no jobs were found",
        "No quotes found!",
        "No teams found.",
    ],
)
def test_an_empty_listing_is_still_empty(sentence: str) -> None:
    body = f"<html><head><title>Shop</title>{PAD}</head><body>{NAV}<p>{sentence}</p></body></html>"
    assert label(body) == "empty"
