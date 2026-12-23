"""Runs and publish-gate situations the fresh reviewer got through.

docs/reviews/ok-truth-1223.md, "The gate". One test per cause.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

import scrapewatch
from scrapewatch.cli.main import main
from scrapewatch.gate import PublishGate
from scrapewatch.models import BAD_LABELS, GuardLabel, ResourceType, Verdict, VerdictStatus
from scrapewatch.redact import redact_headers, redact_url

RULES = (
    "schema_version: 1\nname: books\nkey: [url]\nfields:\n"
    "  title: {type: string, required: true, clean: [whitespace, html_entities]}\n"
    "  price: {type: number, required: true, min: 0, clean: [price]}\n"
    "  url:   {type: url, required: true, clean: [url]}\n"
)
HTML = {"content-type": "text/html; charset=utf-8"}
PAGE = "<html><head><title>Shop</title></head><body>" + "<p>Shoe, £20.00, in stock.</p>" * 80


def _run(args: list[str]) -> Any:
    return CliRunner().invoke(main, args, catch_exceptions=False)


def _books(path: Path, n: int = 400, price: str | None = None) -> Path:
    rows = [
        {"title": f"Book {i}", "price": price or f"£{10 + i % 90}.99", "url": f"https://b.test/{i}"}
        for i in range(n)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def _rules(tmp_path: Path, text: str = RULES) -> Path:
    path = tmp_path / "rules.yml"
    path.write_text(text, encoding="utf-8")
    return path


# --- the run verdict ----------------------------------------------------------------------------


def test_a_response_the_guard_could_not_read_counts_as_bad() -> None:
    assert GuardLabel.UNKNOWN in BAD_LABELS


def test_a_run_of_refused_api_calls_is_held() -> None:
    with scrapewatch.watch("api") as w:
        for i in range(50):
            w.record_response(
                f"https://shop.test/api/items?page={i}",
                status=403,
                headers={"content-type": "application/json"},
                body='{"message": "Forbidden"}',
                resource_type=ResourceType.XHR,
            )
        early = w.verdict
    assert early.status == VerdictStatus.HOLD
    assert "not finished" in early.reasons[0]
    assert w.verdict.status == VerdictStatus.HOLD
    assert "50 of 50 responses, none of them a document" in w.verdict.reasons[0]


def test_a_run_of_bodies_that_could_not_be_read_is_held() -> None:
    import gzip

    packed = gzip.compress(PAGE.encode())  # a body nobody decompressed
    with scrapewatch.watch("packed") as w:
        for i in range(50):
            w.record_response(f"https://shop.test/p/{i}", status=200, headers=HTML, body=packed)
    assert w.verdict.status == VerdictStatus.HOLD
    assert "label unknown" in w.verdict.reasons[0]


def test_a_run_that_recorded_nothing_is_held() -> None:
    with scrapewatch.watch("idle") as w:
        pass
    assert w.verdict.status == VerdictStatus.HOLD
    assert "nothing" in w.verdict.reasons[0].lower()


def test_a_run_of_redirects_to_a_captcha_and_of_empty_pages_is_held() -> None:
    with scrapewatch.watch("bounced") as w:
        for i in range(50):
            w.record_response(
                f"https://shop.test/p/{i}",
                status=302,
                headers={"location": f"/captcha?next=/p/{i}"},
                body=b"",
            )
    assert w.verdict.status == VerdictStatus.HOLD
    with scrapewatch.watch("blank") as w:
        for i in range(50):
            w.record_response(f"https://shop.test/p/{i}", status=200, headers=HTML, body=b"")
    assert w.verdict.status == VerdictStatus.HOLD


def test_a_run_of_good_pages_still_passes() -> None:
    with scrapewatch.watch("fine") as w:
        for i in range(50):
            w.record_response(f"https://shop.test/p/{i}", status=200, headers=HTML, body=PAGE)
        w.record_response(
            "https://shop.test/api/seen",
            status=200,
            headers={},
            body=b"",
            resource_type=ResourceType.XHR,
        )
    assert w.verdict.status == VerdictStatus.PASS


# --- secrets in what is stored -------------------------------------------------------------------


@pytest.mark.parametrize(
    "key",
    [
        *("session_id", "PHPSESSID", "jsessionid", "refresh_token", "id_token", "client_secret"),
        *("csrf_token", "jwt", "X-Amz-Signature", "X-Amz-Security-Token", "X-Amz-Credential"),
        *("api_key", "access_key", "password", "token", "sig"),
    ],
)
def test_a_secret_under_any_of_its_names_is_not_stored(key: str) -> None:
    url = f"https://cdn.shop.test/export.csv?page=2&{key}=MARK123&sort=price"
    out = redact_url(url)
    assert "MARK123" not in out
    assert "page=2" in out
    assert "sort=price" in out
    kept = redact_headers({"Location": f"/login?next=/a&{key}=MARK123"})
    assert "MARK123" not in kept["location"]


@pytest.mark.parametrize(
    "key",
    [
        *("token_type", "page", "keyword", "sort_key", "author", "passage"),
        *("pageToken", "next_page_token", "nextPageToken", "continuation_token", "nextToken"),
        *("max_tokens", "session_count"),
    ],
)
def test_a_key_that_only_looks_like_one_is_kept(key: str) -> None:
    url = f"https://shop.test/search?{key}=plain"
    assert redact_url(url) == url


@pytest.mark.parametrize(
    "key",
    [
        *("subscription-key", "app_key", "authorization", "passphrase", "auth_code"),
        *("code_verifier", "client_key", "license_key"),
    ],
)
def test_more_names_a_secret_goes_by(key: str) -> None:
    out = redact_url(f"https://api.shop.test/v1/items?{key}=MARK123&page=2")
    assert "MARK123" not in out
    assert "page=2" in out


def test_a_session_in_the_path_is_not_stored() -> None:
    """A Java server puts the session of a client without cookies before the query."""
    out = redact_url("https://shop.test/list;jsessionid=0A1B2C3D4E5F6A7B8C9D?page=2")
    assert out == "https://shop.test/list;jsessionid=[redacted]?page=2"
    plain = "https://shop.test/list;sort=price;v=2/items?page=2"
    assert redact_url(plain) == plain


def test_nothing_of_a_signed_link_reaches_the_history(tmp_path: Path) -> None:
    with scrapewatch.watch("links") as w:
        w.record_response(
            "https://cdn.shop.test/export.csv?X-Amz-Signature=SIGMARK&session_id=SESSMARK",
            status=403,
            headers={"content-type": "text/html", "location": "/login?id_token=IDMARK"},
            body="<html><body>Forbidden</body></html>",
        )
    blob = b"".join(p.read_bytes() for p in Path(".scrapewatch").rglob("*") if p.is_file())
    assert blob
    assert not any(m in blob for m in (b"SIGMARK", b"SESSMARK", b"IDMARK"))


# --- the publish gate ---------------------------------------------------------------------------


def test_a_live_path_that_is_a_link_keeps_the_link_and_changes_its_target(tmp_path: Path) -> None:
    served = _books(tmp_path / "served" / "books.jsonl", n=3)
    (tmp_path / "live").mkdir()
    link = tmp_path / "live" / "books.jsonl"
    try:
        link.symlink_to(served)
    except OSError:  # a Windows account that may not make links
        pytest.skip("no symbolic links here")
    new = _books(tmp_path / "new.jsonl")
    got = _run(
        [
            "check",
            str(new),
            "--rules",
            str(_rules(tmp_path)),
            "--history",
            str(tmp_path / "h"),
            "--promote-to",
            str(link),
        ]
    )
    assert got.exit_code == 0, got.output
    assert link.is_symlink()
    assert served.read_bytes() == new.read_bytes()
    gate = PublishGate(link)
    assert gate.output == served.resolve()
    assert gate.verify_live()
    assert gate.promote("nobody", Verdict(status=VerdictStatus.HOLD, reasons=["x"])) is False


def test_checking_the_live_file_itself_is_an_error(tmp_path: Path) -> None:
    live = _books(tmp_path / "live" / "books.jsonl")
    got = _run(
        [
            "check",
            str(live),
            "--rules",
            str(_rules(tmp_path)),
            "--history",
            str(tmp_path / "h"),
            "--promote-to",
            str(live),
        ]
    )
    assert got.exit_code == 3
    assert "is the live file itself" in got.output
    assert not (tmp_path / "h").exists()


def test_a_file_that_would_replace_a_published_one_unseen_is_held(tmp_path: Path) -> None:
    rules = _rules(tmp_path)
    live = tmp_path / "live" / "books.jsonl"
    good = _books(tmp_path / "good.jsonl")
    for _ in range(4):
        args = ["check", str(good), "--rules", str(rules), "--promote-to", str(live)]
        assert _run([*args, "--history", str(tmp_path / "job-history")]).exit_code == 0
    bad = _books(tmp_path / "bad.jsonl", n=100)  # 75% of the rows gone
    args = ["check", str(bad), "--rules", str(rules), "--promote-to", str(live)]
    lost = _run([*args, "--history", str(tmp_path / "another-folder")])
    assert lost.exit_code == 2, lost.output
    assert "does not know that run" in lost.output
    assert f"Earlier runs are looked for in {(tmp_path / 'another-folder').resolve()}" in (
        lost.output
    )
    assert live.read_bytes() == good.read_bytes()
    found = _run([*args, "--history", str(tmp_path / "job-history")])
    assert found.exit_code == 2
    assert "75% below baseline" in found.output


def test_a_history_that_knows_other_runs_but_not_the_published_one_holds(tmp_path: Path) -> None:
    """The job ran from another folder before, with a quarter of the catalogue."""
    rules = _rules(tmp_path)
    live = tmp_path / "live" / "books.jsonl"
    small = _books(tmp_path / "small.jsonl", n=100)
    for _ in range(3):  # no gate yet
        args = ["check", str(small), "--rules", str(rules), "--history", str(tmp_path / "old")]
        assert _run(args).exit_code == 0
    good = _books(tmp_path / "good.jsonl")
    for _ in range(4):
        args = ["check", str(good), "--rules", str(rules), "--promote-to", str(live)]
        assert _run([*args, "--history", str(tmp_path / "job-history")]).exit_code == 0
    args = ["check", str(small), "--rules", str(rules), "--promote-to", str(live)]
    lost = _run([*args, "--history", str(tmp_path / "old")])  # 75% of the rows gone
    assert lost.exit_code == 2, lost.output
    assert "does not know that run and compares this file with 3 other run(s)" in lost.output
    assert live.read_bytes() == good.read_bytes()


def test_a_new_run_name_in_the_same_history_starts_over(tmp_path: Path) -> None:
    rules = _rules(tmp_path)
    live = tmp_path / "live" / "books.jsonl"
    good = _books(tmp_path / "good.jsonl")
    base = ["check", str(good), "--rules", str(rules), "--history", str(tmp_path / "h")]
    assert _run([*base, "--promote-to", str(live)]).exit_code == 0
    renamed = _run([*base, "--promote-to", str(live), "--name", "books-v2"])
    assert renamed.exit_code == 0, renamed.output


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
def test_a_summary_that_cannot_be_printed_does_not_change_the_exit_code(tmp_path: Path) -> None:
    rules = _rules(tmp_path)
    good = _books(tmp_path / "good.jsonl")
    held = _books(tmp_path / "held.jsonl", price="not a price")
    for path, want in ((good, 0), (held, 2)):
        live = tmp_path / f"live-{want}" / "books.jsonl"
        with open("/dev/full", "wb") as full:
            done = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scrapewatch",
                    "check",
                    str(path),
                    "--rules",
                    str(rules),
                    "--history",
                    str(tmp_path / f"h{want}"),
                    "--promote-to",
                    str(live),
                ],
                stdout=full,
                stderr=subprocess.PIPE,
                env={**os.environ, "PYTHONUTF8": "1"},
            )
        assert done.returncode == want, done.stderr
        assert b"could not be written" in done.stderr
        assert live.is_file() == (want == 0)


def test_a_read_error_names_the_file_the_user_gave(tmp_path: Path) -> None:
    broken = tmp_path / "books.jsonl"
    broken.write_text('{"title": "A"}\n{"title": \n', encoding="utf-8")
    got = _run(
        [
            "check",
            str(broken),
            "--rules",
            str(_rules(tmp_path)),
            "--history",
            str(tmp_path / "h"),
            "--promote-to",
            str(tmp_path / "live" / "books.jsonl"),
        ]
    )
    assert got.exit_code == 3
    assert str(broken) in got.output
    assert "scrapewatch-check-" not in got.output


# --- what the summary says to do ----------------------------------------------------------------


def test_the_summary_says_how_to_read_a_price_like_1000(tmp_path: Path) -> None:
    feed = tmp_path / "feed.jsonl"
    rows = [
        {"title": f"Laptop {i}", "price": f"${1000 + i * 7:,}", "url": f"https://s.test/p/{i}"}
        for i in range(10)
    ] + [
        {"title": f"Mouse {i}", "price": f"${10 + i}.99", "url": f"https://s.test/m/{i}"}
        for i in range(190)
    ]
    feed.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    args = ["check", str(feed), "--history", str(tmp_path / "h"), "--rules"]
    got = _run([*args, str(_rules(tmp_path))])
    assert got.exit_code == 1
    assert "clean_options: {locale: us}" in got.output
    us = RULES.replace("clean: [price]}", "clean: [price], clean_options: {locale: us}}")
    said = _run([*args[:-1], "--name", "us", "--rules", str(_rules(tmp_path, us))])
    assert said.exit_code == 0
    assert "hint:" not in said.output


def test_the_summary_says_how_to_read_numbers_from_a_csv(tmp_path: Path) -> None:
    feed = tmp_path / "feed.csv"
    feed.write_text(
        "title,price,url\n" + "".join(f"B{i},{12 + i}.5,https://s.test/{i}\n" for i in range(30)),
        encoding="utf-8",
    )
    plain = RULES.replace(", clean: [price]", "")
    args = ["check", str(feed), "--history", str(tmp_path / "h"), "--rules"]
    got = _run([*args, str(_rules(tmp_path, plain))])
    assert got.exit_code == 2
    assert "Add clean: [number] to the field" in got.output
    fixed = plain.replace("min: 0}", "min: 0, clean: [number]}")
    done = _run([*args[:-1], "--name", "fixed", "--rules", str(_rules(tmp_path, fixed))])
    assert done.exit_code == 0, done.output


def test_the_summary_notes_a_field_no_record_has(tmp_path: Path) -> None:
    typo = RULES + "  prise: {type: number, min: 0}\n"
    feed = _books(tmp_path / "books.jsonl", n=30)
    got = _run(["check", str(feed), "--rules", str(_rules(tmp_path, typo))])
    assert got.exit_code == 0
    assert "note batch.field_absent: No record has the field prise" in got.output


def test_rules_validate_notes_names_no_field_has(tmp_path: Path) -> None:
    typos = RULES.replace("key: [url]", "key: [link]") + "batch:\n  row_count: {hold_pct: 500}\n"
    got = _run(["rules", "validate", str(_rules(tmp_path, typos))])
    assert got.exit_code == 0
    assert got.output.startswith("ok: data rules")
    assert "note: key names 'link'" in got.output
    assert "hold_pct is 500" in got.output
    clean = _run(["rules", "validate", str(_rules(tmp_path))])
    assert "note:" not in clean.output


def test_rules_test_says_where_the_fixtures_are(tmp_path: Path) -> None:
    got = _run(["rules", "test"])  # the working folder of a test holds no checkout
    assert got.exit_code == 3
    assert "not in the installed package" in got.output
