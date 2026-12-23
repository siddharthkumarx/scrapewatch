"""Files that were published though they were not ok, and good files that warned.

Each test is one cause the factory (tests/factory) found, shown on a small hand-written feed
that goes through :func:`scrapewatch.check`, the function behind ``scrapewatch check``.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from scrapewatch import check
from scrapewatch.checks.engine import RecordChecker
from scrapewatch.checks.rules import DataRules
from scrapewatch.errors import ReadError, RulesError
from scrapewatch.history.baselines import aggregate_field, compute_baseline
from scrapewatch.history.stats import FieldStats, StatsAccumulator, text_number
from scrapewatch.history.store import open_store
from scrapewatch.io.readers import read_records
from scrapewatch.models import Run, VerdictStatus

Row = dict[str, Any]
BRANDS = ("Northwind", "Kestrel", "Alder", "Tidewater", "Juniper", "Marlow")
START = date(2026, 12, 1)


def feed(day: int, rows: int = 60, *, stamp: bool = True) -> list[Row]:
    """A small price feed as of ``day``: one price in ten is a little higher that day."""
    out: list[Row] = []
    for i in range(rows):
        price = round(10 + i * 1.5 + (0.5 if (i + day) % 10 == 0 else 0), 2)
        row: Row = {
            "sku": f"SKU-{1000 + i}",
            "title": f"Jacket number {i}",
            "brand": BRANDS[i % len(BRANDS)],
            "price": price,
            "currency": "USD",
        }
        if stamp:
            row["scraped_at"] = (START + timedelta(days=day)).isoformat()
        out.append(row)
    return out


def write(path: Path, rows: list[Row]) -> Path:
    if path.suffix == ".csv":
        names: list[str] = []
        for r in rows:
            names += [k for k in r if k not in names]
        with path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=names)
            writer.writeheader()
            writer.writerows(rows)
    else:
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


class Feed:
    """A feed checked day after day against one history, as a scheduled job does it."""

    def __init__(self, tmp_path: Path, rules: str = "", *, suffix: str = ".jsonl") -> None:
        self.dir = tmp_path
        self.rules = tmp_path / "rules.yml"
        self.rules.write_text("schema_version: 1\nname: feed\n" + rules, encoding="utf-8")
        self.suffix = suffix
        self.runs = 0

    def run(self, rows: list[Row]) -> Run:
        self.runs += 1
        path = write(self.dir / f"day{self.runs}{self.suffix}", rows)
        return check(path, rules=self.rules, history=self.dir / "history")

    def days(self, n: int, **kw: Any) -> list[Run]:
        return [self.run(feed(self.runs, **kw)) for _ in range(n)]


def checks_of(run: Run) -> set[str]:
    return {f.check for f in run.findings if f.severity.value != "info"}


def finding(run: Run, check_id: str) -> Any:
    found = [f for f in run.findings if f.check == check_id and f.severity.value != "info"]
    assert found, f"no {check_id} in {[f.check for f in run.findings]}"
    return found[0]


# --- a feed that warns on every run is still compared with its history -----------------------

FLAWED = "fields:\n  title: {type: string, required: true}\n"


def flawed(day: int) -> list[Row]:
    rows = feed(day)
    rows[7]["title"] = ""
    rows[8]["title"] = ""
    return rows


def test_a_feed_that_always_warns_gets_a_baseline_of_its_warn_runs(tmp_path: Path) -> None:
    f = Feed(tmp_path, FLAWED)
    earlier = [f.run(flawed(d)) for d in range(4)]
    assert [r.verdict.status for r in earlier] == [VerdictStatus.WARN] * 4
    half = f.run(flawed(4)[:25])  # 58% of the rows are gone
    assert half.verdict.status == VerdictStatus.HOLD
    assert "58% below baseline 60" in finding(half, "batch.row_count").message
    assert len(half.verdict.baseline_runs) == 4
    said = [x.message for x in half.findings if x.check == "batch.baseline"]
    assert said == [
        "Fewer than 3 runs passed, so this run is compared with the last 4 runs that ended "
        "in pass or warn (4 in warn)."
    ]


def test_before_three_runs_nothing_is_compared_and_the_run_says_so(tmp_path: Path) -> None:
    f = Feed(tmp_path, FLAWED)
    first, second, third = (f.run(flawed(d)) for d in range(3))
    for run, n in ((first, 0), (second, 0), (third, 0)):
        assert run.verdict.baseline_runs == []
        assert [x.message for x in run.findings if x.check == "batch.baseline"] == [
            f"No baseline yet: {n} of 3 passing runs. History comparisons start once there "
            "are enough."
        ]
    fourth = f.run(flawed(3))
    assert len(fourth.verdict.baseline_runs) == 3


def test_three_passing_runs_are_the_baseline_and_warn_runs_stay_out(tmp_path: Path) -> None:
    f = Feed(tmp_path, FLAWED)
    passing = [f.run(feed(d)) for d in range(3)]
    assert {r.verdict.status for r in passing} == {VerdictStatus.PASS}
    warned = f.run(flawed(3))
    assert warned.verdict.status == VerdictStatus.WARN
    after = f.run(feed(4))
    assert after.verdict.baseline_runs == [r.run_id for r in reversed(passing)]
    assert not [x for x in after.findings if x.check == "batch.baseline"]


def test_a_held_run_is_never_part_of_a_baseline(tmp_path: Path) -> None:
    f = Feed(tmp_path, FLAWED + "batch:\n  row_count: {min_rows: 30}\n")
    kept = [f.run(flawed(d)) for d in range(3)]
    held = f.run(flawed(3)[:10])
    assert held.verdict.status == VerdictStatus.HOLD
    after = f.run(flawed(4))
    assert held.run_id not in after.verdict.baseline_runs
    assert after.verdict.baseline_runs == [r.run_id for r in reversed(kept)]
    with open_store(tmp_path / "history") as store:
        baseline = compute_baseline(store, "feed")
    assert baseline.warn_runs == 4
    assert held.run_id not in baseline.run_ids


# --- a column that is new on every run --------------------------------------------------------


def test_a_scrape_date_is_no_category_that_must_have_been_seen_before(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    runs = f.days(6)
    assert [r.verdict.status for r in runs] == [VerdictStatus.PASS] * 6
    assert all(not checks_of(r) for r in runs)


def test_a_new_value_of_a_real_category_still_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(4)
    rows = feed(4)
    for r in rows[:20]:
        r["currency"] = "EUR"
    run = f.run(rows)
    assert run.verdict.status == VerdictStatus.WARN
    assert "33.3% of currency values were never seen before" in run.verdict.reasons[0]
    assert checks_of(run) == {"batch.distribution.categorical"}


def test_a_field_counts_as_new_on_every_run_only_when_most_of_its_values_are() -> None:
    def stats(values: dict[str, int]) -> FieldStats:
        return FieldStats(count=100, top_values=[[v, c] for v, c in values.items()])

    dates = [stats({f"2026-12-{d:02d}": 100}) for d in (1, 2, 3, 4)]
    assert aggregate_field(dates)["new_every_run"] is True
    brands = [stats({"a": 50, "b": 50}) for _ in range(4)]
    assert aggregate_field(brands)["new_every_run"] is False
    one_new = [stats({"a": 95, f"new{i}": 5}) for i in range(4)]
    assert aggregate_field(one_new)["new_every_run"] is False
    assert aggregate_field([stats({"x": 1})])["new_every_run"] is False  # one run says nothing
    assert aggregate_field([FieldStats(count=5), FieldStats(count=5)])["new_every_run"] is False


def test_a_clock_is_no_distribution_that_shifted(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    for day in range(6):
        rows = feed(day, stamp=False)
        for i, r in enumerate(rows):
            r["fetched_at"] = 1_800_000_000 + day * 86_400 + i  # seconds since 1970
        run = f.run(rows)
        assert run.verdict.status == VerdictStatus.PASS, run.verdict.reasons
    spans = [FieldStats(count=9, p05=float(d * 100), p95=float(d * 100 + 50)) for d in range(4)]
    assert aggregate_field(spans)["moving"] is True
    same = [FieldStats(count=9, p05=1.0, p95=50.0) for _ in range(4)]
    assert aggregate_field(same)["moving"] is False
    assert aggregate_field(spans[:1])["moving"] is False


# --- the share of changed records -------------------------------------------------------------

KEYED = "key: [sku]\n"


def test_a_scrape_date_makes_every_record_count_as_changed_and_the_run_says_why(
    tmp_path: Path,
) -> None:
    f = Feed(tmp_path, KEYED)
    f.days(4)
    run = f.run(feed(4))
    assert run.verdict.status == VerdictStatus.WARN
    assert run.verdict.reasons == [
        "100.0% of 60 records seen in the previous run changed. scraped_at had new values on "
        "every earlier run: if that is a scrape time, name it under "
        "batch.changed_share.ignore."
    ]


IGNORING = KEYED + "batch:\n  changed_share: {warn_below_pct: 1, ignore: [scraped_at]}\n"


def test_an_ignored_field_is_left_out_of_the_share_of_changed_records(tmp_path: Path) -> None:
    f = Feed(tmp_path, IGNORING)
    runs = f.days(5)
    assert [r.verdict.status for r in runs] == [VerdictStatus.PASS] * 5
    # Yesterday's rows under today's date: nothing but the ignored field changed.
    stale = [{**r, "scraped_at": (START + timedelta(days=5)).isoformat()} for r in feed(4)]
    run = f.run(stale)
    assert run.verdict.status == VerdictStatus.WARN
    assert run.verdict.reasons == ["0.0% of 60 records seen in the previous run changed."]


def test_the_run_after_the_ignore_list_changed_is_not_compared(tmp_path: Path) -> None:
    f = Feed(tmp_path, KEYED)
    f.days(3)
    f.rules.write_text("schema_version: 1\nname: feed\n" + IGNORING, encoding="utf-8")
    switched = f.run(feed(3))
    assert switched.verdict.status == VerdictStatus.PASS
    said = [x for x in switched.findings if x.check == "batch.changed_share"]
    assert [x.severity.value for x in said] == ["info"]
    assert said[0].observed == ["scraped_at"]
    assert said[0].expected == []
    assert f.run(feed(4)).verdict.status == VerdictStatus.PASS  # compared again, and quiet


# --- a column that holds one value ------------------------------------------------------------


def test_a_column_that_had_many_values_and_has_one_is_held(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(4)
    rows = feed(4)
    for r in rows:
        r["title"] = "Product"
    run = f.run(rows)
    assert run.verdict.status == VerdictStatus.HOLD
    assert finding(run, "batch.constant").message == (
        "Every title value is the same ('Product'); earlier runs had 60 different values."
    )


def test_a_number_column_that_holds_one_number_is_held(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(4)
    run = f.run([{**r, "price": 9.99} for r in feed(4)])
    assert run.verdict.status == VerdictStatus.HOLD
    assert "Every price value is the same (9.99)" in finding(run, "batch.constant").message


def test_a_column_that_always_held_one_value_is_fine(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    runs = f.days(5)  # currency is USD in every record of every run
    assert "batch.constant" not in checks_of(runs[-1])
    assert runs[-1].verdict.status == VerdictStatus.PASS


def test_the_constant_check_asks_for_enough_values_in_the_baseline(tmp_path: Path) -> None:
    f = Feed(tmp_path, "batch:\n  constant: {severity: warn, min_distinct: 100}\n")
    f.days(4)
    run = f.run([{**r, "title": "Product"} for r in feed(4)])
    assert "batch.constant" not in checks_of(run)  # the baseline had 60 values, under 100


def test_the_constant_check_as_a_warning(tmp_path: Path) -> None:
    f = Feed(tmp_path, "batch:\n  constant: {severity: warn}\n")
    f.days(4)
    run = f.run([{**r, "title": "Product"} for r in feed(4)])
    assert run.verdict.status == VerdictStatus.WARN
    assert finding(run, "batch.constant").severity.value == "warn"


# --- prices times 100 ---------------------------------------------------------------------------

PRICED = "fields:\n  price: {type: number, required: true, clean: [price]}\n"


def test_a_price_field_is_checked_for_a_unit_error_without_being_named(tmp_path: Path) -> None:
    f = Feed(tmp_path, PRICED)
    f.days(4)
    run = f.run([{**r, "price": round(r["price"] * 100)} for r in feed(4)])
    assert run.verdict.status == VerdictStatus.HOLD
    assert "is about 100x the baseline" in finding(run, "batch.unit_error").message


def test_an_empty_list_of_unit_error_fields_turns_the_check_off(tmp_path: Path) -> None:
    f = Feed(tmp_path, PRICED + "batch:\n  unit_error: {fields: []}\n")
    f.days(4)
    run = f.run([{**r, "price": round(r["price"] * 100)} for r in feed(4)])
    assert "batch.unit_error" not in checks_of(run)
    assert "batch.distribution.numeric" in checks_of(run)  # the shift is still seen
    assert run.verdict.status == VerdictStatus.WARN


def test_numbers_a_csv_keeps_as_text_have_a_distribution(tmp_path: Path) -> None:
    f = Feed(tmp_path, suffix=".csv")
    f.days(4)
    run = f.run([{**r, "price": round(r["price"] * 100)} for r in feed(4)])
    assert run.verdict.status == VerdictStatus.WARN
    assert "The distribution of price shifted" in finding(run, "batch.distribution.numeric").message


def test_what_counts_as_a_number_written_as_text() -> None:
    assert text_number("12.50") == 12.5
    assert text_number("-3") == -3.0
    assert text_number("1e3") == 1000.0
    for not_plain in ("", "abc", "$12", "1,299.00", "12 kg", "nan", "inf", "1_000", "9" * 40):
        assert text_number(not_plain) is None, not_plain
    acc = StatsAccumulator()
    for value in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "n/a"):
        acc.add({"mostly": value, "half": value if int(value[0], 36) < 5 else "x"})
    assert acc.numbers("mostly") == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    assert acc.numbers("half") == []  # under nine in ten: a text column with some digits
    stats = acc.result()["mostly"]
    assert stats.numeric_count == 0  # the values are text, and counted as text
    assert stats.distinct_count == 10
    assert stats.p50 == 5.0


# --- rows -------------------------------------------------------------------------------------


def test_a_file_ten_times_its_usual_size_is_held(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(4)
    many = [{**r, "sku": f"{r['sku']}-{k}"} for k in range(11) for r in feed(4)]
    run = f.run(many)
    assert run.verdict.status == VerdictStatus.HOLD
    assert finding(run, "batch.row_count").message == "Row count 660 is 1,000% above baseline 60."
    double = f.run([{**r, "sku": f"{r['sku']}-{k}"} for k in range(2) for r in feed(5)])
    assert double.verdict.status == VerdictStatus.WARN


def test_the_hold_above_can_be_turned_off(tmp_path: Path) -> None:
    f = Feed(tmp_path, "batch:\n  row_count: {hold_above_pct: null}\n")
    f.days(4)
    run = f.run([{**r, "sku": f"{r['sku']}-{k}"} for k in range(11) for r in feed(4)])
    assert run.verdict.status == VerdictStatus.WARN


def test_rows_that_repeat_are_duplicates_when_the_rules_name_no_key(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    rows = feed(0)
    run = f.run(rows + rows[:20])
    assert run.verdict.status == VerdictStatus.WARN
    assert run.verdict.reasons == ["20 records (25.0%) were duplicates."]
    assert run.counts.duplicates == 20
    assert run.counts.usable_records == 60
    assert f.run(feed(1)).counts.duplicates == 0


def test_rows_with_lists_and_objects_are_compared_too() -> None:
    checker = RecordChecker(DataRules())
    row = {"sku": "a", "tags": ["x", "y"], "dims": {"w": 1}}
    assert checker.check(row, run_id="r").usable is True
    again = checker.check({"dims": {"w": 1}, "tags": ["x", "y"], "sku": "a"}, run_id="r")
    assert [x.check for x in again.findings] == ["dup.repeat"]
    assert again.usable is False
    assert checker.check({**row, "tags": ["y", "x"]}, run_id="r").usable is True


# --- a required field that holds something else -------------------------------------------------

QUICKSTART = (
    "key: [url]\n"
    "fields:\n"
    "  title: {type: string, required: true, clean: [whitespace, html_entities]}\n"
    "  price: {type: number, required: true, min: 0, clean: [price]}\n"
    "  url:   {type: url, required: true, clean: [url]}\n"
)


def quotes(n: int = 30, price: Any = None) -> list[Row]:
    return [
        {
            "title": f"Book {i}",
            "price": f"£{10 + i}.99" if price is None else price,
            "url": f"https://books.test/p/{i}",
        }
        for i in range(n)
    ]


def test_a_file_whose_every_price_is_not_a_price_is_held(tmp_path: Path) -> None:
    f = Feed(tmp_path, QUICKSTART)
    assert f.run(quotes()).verdict.status == VerdictStatus.PASS
    run = f.run(quotes(price="N/A"))
    assert run.verdict.status == VerdictStatus.HOLD
    assert run.counts.usable_records == 0
    assert "Only 0 usable record(s); at least 1 are required." in run.verdict.reasons


def test_a_required_field_of_the_wrong_type_makes_a_record_unusable() -> None:
    rules = DataRules.model_validate(
        {"fields": {"price": {"type": "number", "required": True}, "note": {"type": "number"}}}
    )
    checker = RecordChecker(rules)
    assert checker.check({"price": 3, "note": 1}, run_id="r").usable is True
    assert checker.check({"price": "N/A", "note": 2}, run_id="r").usable is False
    # A field that is not required may hold anything: the record stays usable.
    assert checker.check({"price": 4, "note": "soon"}, run_id="r").usable is True


def test_a_number_column_that_turned_into_text_is_held(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    f.days(4)
    run = f.run([{**r, "price": "call us"} for r in feed(4)])
    assert run.verdict.status == VerdictStatus.HOLD
    assert finding(run, "batch.numeric_share").message == (
        "Only 0.0% of the price values are numbers; in earlier runs 100.0% were."
    )
    some = f.run([{**r, "price": "n/a"} if i < 6 else r for i, r in enumerate(feed(5))])
    assert finding(some, "batch.numeric_share").severity.value == "warn"  # 10 points


# --- dates ------------------------------------------------------------------------------------

TODAY = date(2026, 12, 23)


def date_problems(rule: dict[str, Any], value: Any) -> list[str]:
    rules = DataRules.model_validate({"fields": {"at": rule}})
    record = RecordChecker(rules, today=TODAY).check({"at": value}, run_id="r")
    return [f.message for f in record.findings if f.check == "field.date"]


def test_a_date_in_the_future_is_a_finding_when_the_rules_set_a_limit() -> None:
    rule = {"type": "date", "max_days_ahead": 1}
    assert date_problems(rule, "2026-12-23") == []
    assert date_problems(rule, "2026-12-24") == []  # another time zone's today
    assert date_problems(rule, "2026-12-25") == ["at '2026-12-25' is 2 day(s) after today"]
    assert date_problems(rule, "2099-01-01") == ["at '2099-01-01' is 26,307 day(s) after today"]
    assert date_problems({"type": "date"}, "2099-01-01") == []  # no limit, no finding


def test_a_date_that_is_too_old_is_a_finding_when_the_rules_set_a_limit() -> None:
    rule = {"type": "date", "max_age_days": 2}
    assert date_problems(rule, "2026-12-21") == []
    assert date_problems(rule, "2026-12-20") == ["at '2026-12-20' is 3 day(s) old"]


def test_date_limits_read_times_with_and_without_a_zone() -> None:
    rule = {"type": "datetime", "max_days_ahead": 0, "max_age_days": 0}
    assert date_problems(rule, "2026-12-23T23:59:00Z") == []
    assert date_problems(rule, "2026-12-23T23:30:00-05:00") == [
        "at '2026-12-23T23:30:00-05:00' is 1 day(s) after today"
    ]  # 04:30 on the 24th in UTC
    assert date_problems(rule, "2026-12-22 10:00:00") == [
        "at '2026-12-22 10:00:00' is 1 day(s) old"
    ]
    assert date_problems(rule, datetime(2026, 12, 23, 9, tzinfo=UTC)) == []
    assert date_problems({"type": "date", "max_days_ahead": 0}, date(2026, 12, 24)) == [
        "at datetime.date(2026, 12, 24) is 1 day(s) after today"
    ]
    # A value that is no date at all is a type finding, not a date finding.
    assert date_problems(rule, "tomorrow") == []


def test_date_limits_need_a_date_field(tmp_path: Path) -> None:
    with pytest.raises(RulesError, match="max_days_ahead and max_age_days need type: date"):
        Feed(tmp_path, "fields:\n  price: {type: number, max_days_ahead: 1}\n").run(feed(0))


def test_future_dates_in_a_file_are_held_when_most_rows_have_them(tmp_path: Path) -> None:
    f = Feed(tmp_path, "fields:\n  scraped_at: {type: date, max_days_ahead: 1}\n")
    ahead = (datetime.now(UTC).date() + timedelta(days=400)).isoformat()
    rows = feed(0)
    few = f.run([{**r, "scraped_at": ahead} if i < 12 else r for i, r in enumerate(rows)])
    assert few.verdict.status == VerdictStatus.WARN  # 12 of 60: one row in five
    run = f.run([{**r, "scraped_at": ahead} for r in rows])
    assert run.verdict.status == VerdictStatus.HOLD
    assert run.verdict.reasons[0] == (
        "100.0% of records break a rule (60 of 60), above 20%. The findings name the rules."
    )
    assert run.counts.findings_by_severity == {"warn": 60}
    assert [e.check for e in run.evidence.findings] == ["field.date"]


# --- text read in the wrong encoding ----------------------------------------------------------


def test_text_read_in_the_wrong_encoding_warns_without_a_rule(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    rows = feed(0)
    for r in rows[:30]:
        r["brand"] = "Lumière".encode().decode("cp1252")
    run = f.run(rows)
    assert run.verdict.status == VerdictStatus.WARN
    assert run.verdict.reasons == [
        "50.0% of brand values look like text read in the wrong encoding (e.g. 'LumiÃ¨re')."
    ]


def test_text_with_the_replacement_character_warns(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    rows = feed(0)
    for r in rows[:3]:
        r["title"] = "Caf\ufffd cup"
    assert checks_of(f.run(rows)) == {"batch.encoding"}


def test_accents_and_other_scripts_are_no_wrong_encoding(tmp_path: Path) -> None:
    f = Feed(tmp_path)
    rows = feed(0)
    words = ("Lumière", "Måne", "Señal", "Übersee", "SÃO PAULO", "東京", "Москва", "â la carte")
    for i, r in enumerate(rows):
        r["brand"] = words[i % len(words)]
    run = f.run(rows)
    assert run.verdict.status == VerdictStatus.PASS, run.verdict.reasons


def test_a_few_odd_values_under_the_limit_do_not_warn(tmp_path: Path) -> None:
    f = Feed(tmp_path, "batch:\n  encoding_warn_pct: 10\n")
    rows = feed(0)
    for r in rows[:5]:
        r["brand"] = "MÃ¥ne"
    assert f.run(rows).verdict.status == VerdictStatus.PASS


# --- files a spreadsheet wrote ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("semicolons.csv", "sku;title;price\nA1;Jacket, blue;12,50\nA2;Coat;30\n"),
        ("tabs.tsv", "sku\ttitle\tprice\nA1\tJacket, blue\t12,50\nA2\tCoat\t30\n"),
        ("bars.csv", "sku|title|price\nA1|Jacket, blue|12,50\nA2|Coat|30\n"),
    ],
)
def test_a_csv_with_another_separator_is_read_by_its_columns(
    tmp_path: Path, name: str, text: str
) -> None:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    assert list(read_records(path)) == [
        {"sku": "A1", "title": "Jacket, blue", "price": "12,50"},
        {"sku": "A2", "title": "Coat", "price": "30"},
    ]


def test_a_comma_in_the_header_keeps_the_comma(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("sku,note; more\nA1,x; y\n", encoding="utf-8")
    assert list(read_records(path)) == [{"sku": "A1", "note; more": "x; y"}]
    one = tmp_path / "one.csv"
    one.write_text("url\nhttps://shop.test/a;b\n", encoding="utf-8")
    assert list(read_records(one)) == [{"url": "https://shop.test/a;b"}]


@pytest.mark.parametrize("name", ["a.csv", "a.jsonl"])
def test_utf16_without_a_mark_is_an_error_and_not_a_file_of_odd_names(
    tmp_path: Path, name: str
) -> None:
    path = tmp_path / name
    text = "sku,price\nA1,3\n" if name.endswith(".csv") else '{"sku": "A1"}\n'
    path.write_bytes(text.encode("utf-16-le"))
    with pytest.raises(ReadError, match="NUL bytes; is it UTF-16"):
        list(read_records(path))
