"""`scrapewatch check`: the file that goes live is the file that was checked, and a record
without its required fields is not usable (W-18 and W-17 of the 11 Dec audit, its cases)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

import scrapewatch
from scrapewatch.cli.main import main as cli

RULES = """schema_version: 1
name: books
key: [url]
fields:
  title: {type: string, required: true, clean: [whitespace, html_entities]}
  price: {type: number, required: true, min: 0, clean: [price]}
  url:   {type: url, required: true, clean: [url]}
"""
BROKEN = [
    {"title": "", "price": None, "url": f"https://books.toscrape.com/b/{i}"} for i in range(100)
]
GOOD = [
    {"title": f"Book {i}", "price": "£51.77", "url": f"https://books.toscrape.com/b/{i}"}
    for i in range(100)
]


def _write(tmp_path: Path, rows: list[dict[str, Any]]) -> None:
    (tmp_path / "rules.yml").write_text(RULES, "utf-8")
    (tmp_path / "books.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")


def _check(*extra: str) -> Any:
    args = ["check", "books.jsonl", "--rules", "rules.yml", "--history", "hist", *extra]
    return CliRunner().invoke(cli, args)


def test_records_without_their_required_fields_are_not_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, BROKEN)
    run = scrapewatch.check("books.jsonl", rules="rules.yml", history="hist")
    assert run.counts.records == 100
    assert run.counts.usable_records == 0
    assert run.verdict.status.value == "hold"


def test_a_first_run_with_no_title_and_no_price_is_not_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, BROKEN)
    res = _check("--promote-to", "live/books.jsonl")
    assert res.exit_code == 2, res.output
    assert not Path("live/books.jsonl").exists()


def test_one_record_without_a_title_warns_and_is_left_out_of_the_usable_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, [*GOOD[:99], {**GOOD[99], "title": "  "}])
    run = scrapewatch.check("books.jsonl", rules="rules.yml", history="hist")
    assert run.counts.usable_records == 99
    assert run.verdict.status.value == "warn"


def test_the_promoted_file_is_the_file_that_was_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, GOOD)
    checked = Path("books.jsonl").read_bytes()
    import scrapewatch.checks.engine as engine

    real = engine.check

    def check_then_writer_appends(*a: Any, **kw: Any) -> Any:
        run = real(*a, **kw)
        with open("books.jsonl", "a", encoding="utf-8") as fh:  # the scraper is still writing
            fh.write('{"title": "", "price": null, "url": null}\n' * 500)
        return run

    monkeypatch.setattr(engine, "check", check_then_writer_appends)
    res = _check("--promote-to", "live/books.jsonl")
    assert res.exit_code == 0, res.output
    assert Path("live/books.jsonl").read_bytes() == checked, "unchecked rows went live"
    assert len(Path("books.jsonl").read_bytes()) > len(checked)  # the source kept its rows
