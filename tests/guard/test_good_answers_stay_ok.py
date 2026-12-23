"""Good answers that the fixes of the outside review had turned into alarms.

docs/reviews/ok-truth-1223.md, "The gate: a second outside tester". He was given the fixes
of the first review and looked for good data they now hold. One test per cause.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import scrapewatch
from scrapewatch.guard.classify import classify
from scrapewatch.models import GuardResult, VerdictStatus

HTML = {"content-type": "text/html; charset=utf-8"}
JSON = {"content-type": "application/json"}
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)) * 40
PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n" + bytes(range(256)) * 40
PAGE = (
    "<!doctype html><html><head><title>Shoes</title></head><body>"
    + "<p>Shoe, size 42, in stock, 59.00</p>" * 80
    + "</body></html>"
)


def label(**kw: Any) -> GuardResult:
    kw.setdefault("status", 200)
    kw.setdefault("url", "https://shop.test/x")
    return classify(**kw)


# --- a download that is no text ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "body"),
    [("image/png", PNG), ("application/pdf", PDF), ("application/octet-stream", PNG)],
)
def test_a_binary_download_under_its_own_content_type_is_ok(kind: str, body: bytes) -> None:
    got = label(headers={"content-type": kind}, body=body)
    assert got.label.value == "ok"
    assert got.signals == ["binary body under its own content type: not read"]


@pytest.mark.parametrize("kind", ["text/html", "application/json", "text/plain", None])
def test_bytes_that_should_have_been_text_are_still_unknown(kind: str | None) -> None:
    headers = {"content-type": kind} if kind else {}
    assert label(headers=headers, body=PNG).label.value == "unknown"


def test_a_refusal_page_sent_as_a_download_is_still_read() -> None:
    page = (
        "<html><head><title>Access denied</title></head><body><h1>Access denied</h1>"
        "<p>You do not have permission to access this page.</p></body></html>"
    )
    got = label(status=403, headers={"content-type": "application/octet-stream"}, body=page)
    assert got.label.value != "ok"


def test_a_run_that_downloads_images_and_pdfs_passes(tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCRAPEWATCH_HISTORY__PATH", str(tmp_path / "history"))
    with scrapewatch.watch("pages-and-their-images") as w:
        for i in range(25):
            w.record_response(f"https://shop.test/p/{i}", status=200, headers=HTML, body=PAGE)
            w.record_response(
                f"https://shop.test/img/{i}.png",
                status=200,
                headers={"content-type": "image/png"},
                body=PNG,
            )
    assert w.verdict.status == VerdictStatus.PASS, w.verdict.reasons
    with scrapewatch.watch("pdf-datasheets") as w:
        for i in range(50):
            w.record_response(
                f"https://shop.test/docs/{i}.pdf",
                status=200,
                headers={"content-type": "application/pdf"},
                body=PDF,
            )
    assert w.verdict.status == VerdictStatus.PASS, w.verdict.reasons


def test_a_run_of_head_requests_passes(tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCRAPEWATCH_HISTORY__PATH", str(tmp_path / "history"))
    with scrapewatch.watch("link-check") as w:
        for i in range(50):
            w.record_response(
                f"https://shop.test/p/{i}", method="HEAD", status=200, headers=HTML, body=b""
            )
    assert w.verdict.status == VerdictStatus.PASS, w.verdict.reasons
    assert w.run.counts.by_label == {"ok": 50}


# --- JSON that says something about its own record -----------------------------------------------


@pytest.mark.parametrize(
    "doc",
    [
        {"sku": "A-1", "in_stock": False, "message": "Currently unavailable"},
        {"id": 7, "author": "bob", "message": "I was blocked by the bot check yesterday"},
        {"id": 7, "detail": "Scheduled maintenance of the pool on Sunday", "price": 12.5},
        {"name": "Quota Planner 2027", "price": 9.5, "reason": "Sign in to see member price"},
        {"captcha_provider": "recaptcha", "locale": "en", "currency": "EUR"},
        {"captcha_provider": "recaptcha"},
        {"success": 0, "skipped": 12, "message": "Nothing new to import"},
        {"job_id": 17, "status": "failed"},
        {"job_id": 17, "status": "failed", "queue": "night"},
    ],
)
def test_a_record_that_says_something_about_itself_is_ok(doc: dict[str, object]) -> None:
    got = label(headers=JSON, body=json.dumps(doc))
    assert (got.label.value, got.rule_id) == ("ok", None)


@pytest.mark.parametrize(
    "doc",
    [
        {"message": "Forbidden"},
        {"message": "Currently unavailable"},
        {"message": "Forbidden", "request_id": "9f2c", "timestamp": "2026-12-23T10:00:00Z"},
        {"detail": "Request was throttled.", "retry_after": 60},
        {"success": 0, "message": "Access denied"},
        {"status": "error"},
        {"status": "failed", "data": None},
        {"captcha": "required", "url": "/captcha"},
        {"requires_captcha": True},
    ],
)
def test_an_answer_that_is_nothing_but_a_refusal_is_still_caught(doc: dict[str, object]) -> None:
    assert label(headers=JSON, body=json.dumps(doc)).label.value != "ok"


def test_an_api_whose_records_carry_a_message_passes(tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SCRAPEWATCH_HISTORY__PATH", str(tmp_path / "history"))
    with scrapewatch.watch("stock-api") as w:
        for i in range(50):
            ok = i % 10 >= 3
            doc = {"sku": f"A-{i}", "in_stock": ok, "message": "In stock" if ok else "Sold out"}
            if not ok:
                doc["message"] = "Currently unavailable"
            w.record_response(
                f"https://shop.test/api/stock/A-{i}",
                status=200,
                headers=JSON,
                body=json.dumps(doc),
                resource_type="xhr",
            )
    assert w.verdict.status == VerdictStatus.PASS, w.verdict.reasons


def test_json_documents_one_after_another_are_whole() -> None:
    assert label(headers=JSON, body='{"a":1}{"a":2}{"a":3}').label.value == "ok"
    assert label(headers=JSON, body='{"a":1} {"a":2}\n').label.value == "ok"
    cut = label(headers=JSON, body='{"a":1}{"a":2}{"a":')
    assert (cut.label.value, cut.rule_id) == ("error", "generic.error.incomplete")


# --- a redirect to a page about the word ---------------------------------------------------------

LONG = "<p>" + " ".join(f"Paragraph {i} of a long and ordinary page." for i in range(60)) + "</p>"


def _page(title: str) -> bytes:
    return (
        f"<!doctype html><html><head><title>{title}</title></head><body><main><h1>{title}</h1>"
        f"{LONG}</main></body></html>"
    ).encode()


@pytest.mark.parametrize(
    ("title", "asked", "final"),
    [
        ("Forbidden - a novel", "https://shop.test/p/8812", "https://shop.test/books/forbidden"),
        ("Blocked drains", "https://shop.test/c/17", "https://shop.test/drains/blocked/"),
        ("CAPTCHA - Encyclopedia", "https://wiki.test/?curid=55", "https://wiki.test/wiki/captcha"),
        ("Forbidden rice", "https://shop.test/p/3", "https://shop.test/products/forbidden-rice"),
    ],
)
def test_a_redirect_to_a_slug_that_is_the_word_is_ok(title: str, asked: str, final: str) -> None:
    got = label(headers=HTML, body=_page(title), url=asked, final_url=final)
    assert (got.label.value, got.rule_id) == ("ok", None)
    path = final.split(".test", 1)[1]
    unfollowed = label(status=301, headers={"location": path}, body=b"", url=asked)
    assert unfollowed.rule_id != "generic.redirect.block"


@pytest.mark.parametrize(
    "final",
    [
        "https://shop.test/captcha?next=%2Fc%2Fshoes",
        "https://shop.test/blocked.html",
        "https://shop.test/en/access-denied",
        "https://shop.test/errors/validateCaptcha?id=4",
        "https://shop.test/sorry/captcha",
        "https://shop.test/are-you-human",
    ],
)
def test_a_redirect_to_a_block_page_is_still_caught(final: str) -> None:
    got = label(headers=HTML, body=_page("Shop"), url="https://shop.test/c/shoes", final_url=final)
    assert (got.label.value, got.rule_id) == ("redirect", "generic.redirect.block")


def test_a_status_board_that_reloads_itself_is_ok() -> None:
    board = (
        "<html><head><title>Status</title><meta http-equiv='refresh' content='5; url=/status'>"
        "</head><body><h1>Status</h1><ul>"
        + "".join(f"<li>Service number {i}: all systems operational</li>" for i in range(30))
        + "</ul></body></html>"
    )
    assert len(board) < 4096
    got = label(headers=HTML, body=board, url="https://status.test/status")
    assert (got.label.value, got.rule_id) == ("ok", None)
    stub = (
        "<html><head><meta http-equiv='refresh' content='0; url=/elsewhere'></head>"
        "<body>Redirecting...</body></html>"
    )
    got = label(headers=HTML, body=stub, url="https://shop.test/p/1")
    assert (got.label.value, got.rule_id) == ("redirect", "generic.redirect.meta_refresh")
