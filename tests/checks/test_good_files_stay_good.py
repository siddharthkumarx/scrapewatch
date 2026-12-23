"""Files the second outside tester got through, and good files the first fixes held.

docs/reviews/ok-truth-1223.md, "The gate: a second outside tester". One test per cause, each
on a small hand-written feed that goes through :func:`scrapewatch.check`.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest

from scrapewatch import check
from scrapewatch.checks.rules import DataRules, rule_notes, unit_fields
from scrapewatch.models import Run, VerdictStatus

Row = dict[str, Any]
HOLD, WARN, PASS = VerdictStatus.HOLD, VerdictStatus.WARN, VerdictStatus.PASS
HEAD = "schema_version: 1\nname: shop\n"
CLEANED = HEAD + (
    "key: [url]\nfields:\n"
    "  title: {type: string, required: true, clean: [whitespace]}\n"
    "  price: {type: number, required: true, min: 0, clean: [price]}\n"
    "  url:   {type: url, required: true, clean: [url]}\n"
)
NUMERIC = HEAD + (
    "key: [url]\nfields:\n"
    "  title: {type: string, required: true}\n"
    "  price: {type: number, required: true, min: 0}\n"
    "  url:   {type: url, required: true}\n"
)
NO_KEY = CLEANED.replace("key: [url]\n", "")


def rows(day: int, *, numeric: bool = False, change: Any = None) -> list[Row]:
    """A table shop as of ``day``: one price in twenty is 3% higher that day."""
    r = random.Random(7)
    out: list[Row] = []
    for i in range(200):
        p = round((20 + r.random() * 180) * (1.03 if (i + day * 13) % 20 == 0 else 1), 2)
        if change is not None:
            p = change(i, p)
        out.append(
            {
                "title": f"Oak table {i}",
                "price": p if numeric else f"£{p:.2f}",
                "url": f"https://shop.test/p/table-{i}.html",
            }
        )
    return out


class Feed:
    """One feed, checked day after day against one history."""

    def __init__(self, tmp_path: Path, rules: str = CLEANED) -> None:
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


# --- prices that come as numbers, with no cleaner ------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        lambda i, p: round(p * 100, 2) if i % 10 == 0 else p,  # one price in ten times 100
        lambda i, p: round(p * 10, 2),  # every price times 10
        lambda i, p: round(p * 60, 2),  # every price in another currency
    ],
)
def test_a_unit_error_in_prices_that_are_numbers_is_held(tmp_path: Path, change: Any) -> None:
    f = Feed(tmp_path, NUMERIC)
    f.days(numeric=True)
    run = f.run(rows(4, numeric=True, change=change))
    assert run.verdict.status == HOLD, run.verdict.reasons
    assert found(run, "batch.unit_error")


def test_which_fields_are_checked_for_a_unit_error() -> None:
    rules = DataRules.model_validate(
        {
            "fields": {
                "price": {"type": "number"},
                "sale_price": {"type": "number"},
                "shippingCost": {"type": "number"},
                "PRICE_EUR": {"type": "integer"},
                "was": {"type": "number", "clean": ["price"]},
                "rating": {"type": "number"},
                "stock": {"type": "integer"},
                "pricing_note": {"type": "string"},
                "priceless": {"type": "number"},
            }
        }
    )
    assert unit_fields(rules) == ["price", "sale_price", "shippingCost", "PRICE_EUR", "was"]
    assert not [n for n in rule_notes(rules) if "unit_error" in n]
    unnamed = DataRules.model_validate({"fields": {"eur": {"type": "number"}}})
    (note,) = rule_notes(unnamed)
    assert note.startswith("batch.unit_error checks no field")
    named = {"fields": {"eur": {"type": "number"}}, "batch": {"unit_error": {"fields": ["eur"]}}}
    assert rule_notes(DataRules.model_validate(named)) == []


# --- rules without a key -------------------------------------------------------------------------


def test_a_file_of_another_site_under_rules_without_a_key_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path, NO_KEY)
    f.days()
    other = [
        {
            "title": f"Garden chair model {i}",
            "price": row["price"],
            "url": f"https://other-shop.test/item/{i}",
        }
        for i, row in enumerate(rows(4))
    ]
    run = f.run(other)
    assert run.verdict.status == WARN, run.verdict.reasons
    (finding,) = found(run, "batch.new_keys")
    assert "200 of 200" in finding.message
    assert "name no `key`" in finding.message


def test_rules_without_a_key_say_nothing_new_about_a_feed_that_stands_still(
    tmp_path: Path,
) -> None:
    """Row hashes are stored for them now; "no record changed" must not become a warning."""
    f = Feed(tmp_path, NO_KEY + "batch: {changed_share: {warn_below_pct: 1, ignore: [title]}}\n")
    for _ in range(5):
        run = f.run(rows(0))
        assert run.verdict.status == PASS, run.verdict.reasons
    f.rules.write_text(NO_KEY, encoding="utf-8")  # the ignore list goes: every hash is new
    run = f.run(rows(0))
    assert not found(run, "batch.new_keys"), run.verdict.reasons


def test_rows_that_change_on_every_run_are_not_compared(tmp_path: Path) -> None:
    """A feed without a key whose every row carries the time it was read."""
    f = Feed(tmp_path, NO_KEY)
    for day in range(6):
        data = [dict(r, title=f"{r['title']} (read on day {day})") for r in rows(day)]
        run = f.run(data)
        assert run.verdict.status == PASS, run.verdict.reasons


# --- a new line of products ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "new",
    [
        [(f"Felt pad set {i}", 0.99 + i * 0.07) for i in range(15)],
        [(f"Walnut boardroom table {i}", 2500 + i * 100) for i in range(15)],
    ],
)
def test_a_new_line_of_products_with_prices_of_its_own_is_not_held(
    tmp_path: Path, new: list[tuple[str, float]]
) -> None:
    f = Feed(tmp_path)
    f.days()
    extra = [
        {"title": t, "price": f"£{p:.2f}", "url": f"https://shop.test/p/new-{i}.html"}
        for i, (t, p) in enumerate(new)
    ]
    run = f.run(rows(4) + extra)
    assert run.verdict.status == WARN, run.verdict.reasons
    (finding,) = found(run, "batch.unit_error")
    assert "Up to 15 of them are in records the previous run did not have" in finding.message


def test_far_prices_in_records_the_last_run_had_are_still_held(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days()
    run = f.run(rows(4, change=lambda i, p: round(p * 100, 2) if i % 10 == 0 else p))
    assert run.verdict.status == HOLD
    assert "20 of 200" in found(run, "batch.unit_error")[0].message


# --- a value the cleaner would not guess at ------------------------------------------------------


def test_a_price_range_in_an_optional_field_is_a_flag_not_a_broken_rule(tmp_path: Path) -> None:
    f = Feed(tmp_path, CLEANED + "  was_price: {type: number, clean: [price]}\n")
    for day in range(3):
        data = rows(day)
        for i, r in enumerate(data):
            r["was_price"] = "£10.00 \u2013 £15.00" if i % 10 < 3 else "£25.00"
        run = f.run(data)
        assert run.verdict.status == WARN, run.verdict.reasons
        assert run.counts.rule_breaking_records == 0
        assert run.counts.usable_records == 200


def test_a_value_that_cannot_be_cleaned_in_a_required_field_still_counts(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    data = rows(0)
    for r in data[:60]:
        r["price"] = "£10.00 \u2013 £15.00"
    run = f.run(data)
    assert run.verdict.status == HOLD
    assert run.counts.rule_breaking_records == 60


# --- warnings that good feeds got on every run ---------------------------------------------------


def test_one_price_that_changes_for_a_day_and_returns_is_no_old_copy(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    a = rows(0)
    b = [dict(r) for r in a]
    b[3]["price"] = "£9.99"  # one table is on offer for a day
    last = [f.run(d) for d in (a, a, a, b, a)][-1]
    assert last.verdict.status == PASS, last.verdict.reasons
    assert not found(last, "batch.old_copy")


def test_a_copy_of_an_earlier_run_still_warns_and_can_be_turned_off(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(5)
    old = f.run(rows(1))  # the file of four runs ago
    assert found(old, "batch.old_copy")
    (tmp_path / "off").mkdir()
    off = Feed(tmp_path / "off", CLEANED + "batch: {old_copy_min_pct: null}\n")
    off.days(5)
    assert not found(off.run(rows(1)), "batch.old_copy")


def test_a_field_named_for_the_page_it_keeps_may_hold_pages(tmp_path: Path) -> None:
    f = Feed(tmp_path, CLEANED + "  html:  {type: string}\n")
    data = [
        dict(r, html=f"<!DOCTYPE html><html><head><title>{r['title']}</title></head></html>")
        for r in rows(0)
    ]
    run = f.run(data)
    assert run.verdict.status == PASS, run.verdict.reasons
    wrong = [dict(r, title="<title>403 Forbidden</title><h1>Forbidden</h1>") for r in rows(0)]
    assert found(Feed(tmp_path, CLEANED).run(wrong), "batch.markup")
