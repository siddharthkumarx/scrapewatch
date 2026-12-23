"""Files the fresh reviewer got published though they were not ok.

docs/reviews/ok-truth-1223.md, "The gate". One test per cause, each on a small hand-written
feed that goes through :func:`scrapewatch.check`, the function behind ``scrapewatch check``.
"""

from __future__ import annotations

import json
import random
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from scrapewatch import check
from scrapewatch.checks.engine import RecordChecker
from scrapewatch.checks.rules import DataRules, rule_notes
from scrapewatch.errors import ReadError
from scrapewatch.history.stats import is_number, mean
from scrapewatch.models import Run, VerdictStatus

Row = dict[str, Any]
QUICK = (
    "schema_version: 1\nname: books\nkey: [url]\nfields:\n"
    "  title: {type: string, required: true, clean: [whitespace, html_entities]}\n"
    "  price: {type: number, required: true, min: 0, clean: [price]}\n"
    "  url:   {type: url, required: true, clean: [url]}\n"
)
STRICT = (
    "schema_version: 1\nname: books\nkey: [url]\nfields:\n"
    "  title: {type: string, required: true}\n"
    "  price: {type: number, required: true, min: 0, max: 1000}\n"
    "  url:   {type: url, required: true}\n"
)
HOLD, WARN, PASS = VerdictStatus.HOLD, VerdictStatus.WARN, VerdictStatus.PASS


def rows(day: int, n: int = 200, *, numeric: bool = False) -> list[Row]:
    """A book list as of ``day``: one price in twenty is 3% higher that day."""
    r = random.Random(7)
    out: list[Row] = []
    for i in range(n):
        p = round((5 + r.random() * 95) * (1.03 if (i + day * 13) % 20 == 0 else 1), 2)
        out.append(
            {
                "title": f"Book number {i} of the shelf",
                "price": p if numeric else f"£{p:.2f}",
                "url": f"https://books.test/catalogue/book-{i}.html",
            }
        )
    return out


class Feed:
    """One feed, checked day after day against one history."""

    def __init__(self, tmp_path: Path, rules: str = QUICK) -> None:
        self.dir = tmp_path
        self.rules = tmp_path / "rules.yml"
        self.rules.write_text(rules, encoding="utf-8")
        self.runs = 0

    def run(self, data: list[Row]) -> Run:
        self.runs += 1
        path = self.dir / f"day{self.runs}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")
        return check(path, rules=self.rules, history=self.dir / "history")

    def days(self, n: int = 4, **kw: Any) -> None:
        for day in range(n):
            assert self.run(rows(day, **kw)).verdict.status == PASS


def found(run: Run, check_id: str) -> list[Any]:
    return [f for f in run.findings if f.check == check_id]


def price(row: Row, factor: float) -> Row:
    return dict(row, price=f"£{float(row['price'][1:]) * factor:.2f}")


# --- a file in which most rows break a rule ----------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        lambda r: dict(r, price=r["price"] * 7000),  # above the rule's max
        lambda r: dict(r, price=-r["price"]),  # below its min
        lambda r: dict(r, price=float("nan")),  # no number at all
        lambda r: dict(r, url=r["url"].replace("https://", "")),  # no URL
    ],
)
def test_a_file_whose_every_row_breaks_a_rule_is_held(tmp_path: Path, change: Any) -> None:
    f = Feed(tmp_path, STRICT)
    run = f.run([change(r) for r in rows(0, numeric=True)])
    assert run.verdict.status == HOLD
    assert any("break a rule (200 of 200)" in reason for reason in run.verdict.reasons)
    assert run.counts.rule_breaking_records == 200


def test_a_few_rows_that_break_a_rule_warn_as_before(tmp_path: Path) -> None:
    f = Feed(tmp_path, STRICT)
    data = rows(0, numeric=True)
    for r in data[:30]:  # 15%
        r["price"] = 5000
    assert f.run(data).verdict.status == WARN


def test_the_hold_on_rule_breaking_rows_can_be_turned_off(tmp_path: Path) -> None:
    f = Feed(tmp_path, STRICT + "verdict: {rule_break_hold_pct: null}\n")
    run = f.run([dict(r, price=5000) for r in rows(0, numeric=True)])
    assert run.verdict.status == WARN


def test_what_is_a_number() -> None:
    assert is_number(Decimal("12.50"))
    assert is_number(10**400) is False
    assert not is_number(float("nan"))
    assert not is_number(True)
    assert mean([1e308, 1e308, 1e308]) == pytest.approx(1e308)
    rules = DataRules.model_validate(
        {"fields": {"price": {"type": "number", "required": True, "min": 0, "max": 1000}}}
    )
    checker = RecordChecker(rules)
    assert checker.check({"price": Decimal("12.50")}, run_id="r").findings == []
    for bad in (float("nan"), float("inf"), Decimal("NaN")):
        got = checker.check({"price": bad}, run_id="r").findings
        assert [f.check for f in got] == ["field.type"], bad
    over = checker.check({"price": Decimal("1e400")}, run_id="r").findings
    assert [f.check for f in over] == ["field.range"]


def test_numbers_at_the_edge_of_a_float_do_not_crash_the_check(tmp_path: Path) -> None:
    f = Feed(tmp_path, STRICT)
    run = f.run([dict(r, price=1e308) for r in rows(0, n=3, numeric=True)])
    assert run.verdict.status == HOLD  # above max, and no fault while averaging


# --- numbers in another unit, scale or currency -------------------------------------------------


@pytest.mark.parametrize("factor", [10, 60, 0.1, 1 / 80])
def test_a_median_that_moved_five_times_or_more_is_held(tmp_path: Path, factor: float) -> None:
    f = Feed(tmp_path)
    f.days()
    run = f.run([price(r, factor) for r in rows(4)])
    assert run.verdict.status == HOLD
    assert "more than 5x away" in found(run, "batch.unit_error")[0].message


@pytest.mark.parametrize("factor", [1.2, 3, 0.4])
def test_a_median_that_moved_less_is_not_called_a_unit_error(tmp_path: Path, factor: float) -> None:
    f = Feed(tmp_path)
    f.days()
    run = f.run([price(r, factor) for r in rows(4)])
    assert found(run, "batch.unit_error") == []


def test_the_shift_check_can_be_turned_off(tmp_path: Path) -> None:
    f = Feed(tmp_path, QUICK + "batch:\n  unit_error: {shift_factor: null, outlier_factor: null}\n")
    f.days()
    run = f.run([price(r, 10) for r in rows(4)])
    assert found(run, "batch.unit_error") == []


@pytest.mark.parametrize(
    ("every", "want"),
    [(10, HOLD), (40, WARN), (200, PASS)],  # 10%, 2.5% and 0.5% of the prices
)
def test_some_prices_times_100_leave_the_median_and_are_still_seen(
    tmp_path: Path, every: int, want: VerdictStatus
) -> None:
    f = Feed(tmp_path)
    f.days()
    data = [price(r, 100) if i % every == 3 else r for i, r in enumerate(rows(4))]
    run = f.run(data)
    assert run.verdict.status == want
    assert bool(found(run, "batch.unit_error")) == (want != PASS)


def test_some_prices_divided_by_100_are_seen_too(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    run = f.run([price(r, 0.01) if i % 10 == 3 else r for i, r in enumerate(rows(4))])
    assert run.verdict.status == HOLD
    assert "outside what earlier runs held" in found(run, "batch.unit_error")[0].message


# --- records that are not the feed's ------------------------------------------------------------


def test_a_file_whose_every_key_is_new_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    moved = [dict(r, url=r["url"].replace("books.test", "other-shop.test")) for r in rows(4)]
    run = f.run(moved)
    assert run.verdict.status == WARN
    assert "200 of 200" in found(run, "batch.new_keys")[0].message


def test_new_keys_can_hold(tmp_path: Path) -> None:
    f = Feed(tmp_path, QUICK + "batch:\n  changed_share: {new_keys_hold_pct: 50}\n")
    f.days()
    moved = [dict(r, url=r["url"].replace("books.test", "other-shop.test")) for r in rows(4)]
    assert f.run(moved).verdict.status == HOLD


def test_a_feed_that_grows_or_swaps_some_records_is_not_told_off(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    data = rows(4)[:150] + [
        dict(r, url=r["url"].replace("book-", "new-book-")) for r in rows(4)[150:]
    ]
    assert found(f.run(data), "batch.new_keys") == []  # a quarter of the keys is new


def test_a_feed_with_new_keys_on_every_run_is_not_told_off(tmp_path: Path) -> None:
    f = Feed(tmp_path)

    def news(day: int) -> list[Row]:
        return [
            dict(r, url=f"https://news.test/2026/12/{day + 1:02d}/story-{i}")
            for i, r in enumerate(rows(day, n=60))
        ]

    for day in range(4):
        assert f.run(news(day)).verdict.status == PASS
    run = f.run(news(4))
    assert found(run, "batch.new_keys") == []
    assert run.verdict.status == PASS


def test_a_web_page_where_a_value_belongs_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    page = "<html><body><h1>403 Forbidden</h1></body></html>"
    data = [dict(r, title=page) if i % 4 == 0 else r for i, r in enumerate(rows(0))]
    run = f.run(data)
    assert run.verdict.status == WARN
    assert found(run, "batch.markup")[0].field == "title"


def test_a_headline_about_markup_is_a_headline(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    data = [dict(r, title=f"How to write the <title> and <body> tags, part {i}") for i, r in
            enumerate(rows(0))]  # fmt: skip
    run = f.run(data)
    assert found(run, "batch.markup") == []
    (tmp_path / "off").mkdir()
    off = Feed(tmp_path / "off")
    off.rules.write_text(QUICK + "batch: {markup_warn_pct: null}\n", encoding="utf-8")
    pages = [dict(r, title="<!DOCTYPE html><html><body>x</body></html>") for r in rows(0)]
    assert found(off.run(pages), "batch.markup") == []


# --- an old copy --------------------------------------------------------------------------------


def test_the_file_of_four_days_ago_again_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    run = f.run(rows(0))
    assert run.verdict.status == WARN
    assert "4 runs ago" in found(run, "batch.old_copy")[0].message


def test_a_site_that_did_not_change_is_no_old_copy(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    again = f.run(rows(3))  # the same as the run before
    assert again.verdict.status == PASS
    assert found(again, "batch.old_copy") == []
    other = f.run(rows(9))  # a day nobody has seen
    assert found(other, "batch.old_copy") == []


# --- rules that are valid and check nothing ------------------------------------------------------

TYPOS = (
    "schema_version: 1\nname: books\nkey: [link]\nfields:\n"
    "  title: {type: string, required: true}\n"
    "  prise: {type: number, min: 0, clean: [price]}\n"
    "batch:\n  row_count: {warn_pct: 200, hold_pct: 500}\n"
    "  unit_error: {fields: [prices]}\n  changed_share: {ignore: [scrapd_at]}\n"
)


def test_rule_notes_name_what_checks_nothing(tmp_path: Path) -> None:
    path = tmp_path / "typos.yml"
    path.write_text(TYPOS, encoding="utf-8")
    from scrapewatch.checks.rules import load_data_rules

    notes = "\n".join(rule_notes(load_data_rules(path)))
    for name in ("'link'", "'prices'", "'scrapd_at'", "hold_pct is 500", "warn_pct is 200"):
        assert name in notes
    quick = tmp_path / "quick.yml"
    quick.write_text(QUICK, encoding="utf-8")
    assert rule_notes(load_data_rules(quick)) == []


def test_a_field_the_rules_name_and_no_record_has_is_noted(tmp_path: Path) -> None:
    f = Feed(tmp_path, TYPOS)
    run = f.run(rows(0))
    absent = {x.field for x in found(run, "batch.field_absent")}
    assert absent == {"prise", "link", "prices"}
    assert all(x.severity.value == "info" for x in found(run, "batch.field_absent"))
    (tmp_path / "q").mkdir()
    assert found(Feed(tmp_path / "q").run(rows(0)), "batch.field_absent") == []


# --- a file a Windows shell wrote ----------------------------------------------------------------


def test_a_utf16_file_is_named_as_one(tmp_path: Path) -> None:
    path = tmp_path / "books.jsonl"
    path.write_text('{"title": "A", "price": 1}\n', encoding="utf-16")
    rules = tmp_path / "rules.yml"
    rules.write_text(QUICK, encoding="utf-8")
    with pytest.raises(ReadError, match="UTF-16"):
        check(path, rules=rules, history=tmp_path / "h")
