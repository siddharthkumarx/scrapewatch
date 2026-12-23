"""A big file costs time and memory by the row, and no more (measured for 0.3.0).

One million rows of a shop feed (CSV, seven columns, three cleaned fields, a key) took 147 s
and 756 MiB on the machine of the night run of 23 December 2026
(``benchmarks/big_file.py``, ``checks/results/2026-12-23-big-file/``): about 0.15 ms and
0.7 KiB a row, because every key and every distinct text value is kept until the end
(duplicates, the changed share and the statistics need them). These tests do not repeat the
million; they fail when the cost stops being by the row: time that grows faster than the
rows, or memory per row that doubles.
"""

from __future__ import annotations

import csv
import time
import tracemalloc
from pathlib import Path

import pytest

import scrapewatch

pytestmark = pytest.mark.perf

RULES = """\
schema_version: 1
name: feed
key: [url]
fields:
  title: {type: string, required: true, clean: [whitespace, html_entities]}
  price: {type: number, required: true, min: 0, clean: [price]}
  url:   {type: url, required: true, clean: [url]}
"""
HOST = "https" + "://shop.test"


def _feed(path: Path, rows: int) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["sku", "title", "brand", "price", "currency", "in_stock", "url"])
        for i in range(rows):
            out.writerow(
                [f"SKU-{i}", f"trail shoes no. {i}", "Senal", f"{20 + i % 70}.90", "USD", "true",
                 f"{HOST}/p/{i}?v=0"]
            )  # fmt: skip
    return path


def _seconds(tmp_path: Path, rows: int) -> float:
    feed = _feed(tmp_path / f"feed-{rows}.csv", rows)
    rules = tmp_path / "rules.yml"
    rules.write_text(RULES, encoding="utf-8")
    t0 = time.perf_counter()
    run = scrapewatch.check(feed, rules=rules, history=tmp_path / f"history-{rows}")
    seconds = time.perf_counter() - t0
    assert run.counts.records == rows
    assert run.verdict.status.value == "pass"
    return seconds


def test_time_of_a_file_grows_with_its_rows_and_no_faster(tmp_path: Path) -> None:
    _seconds(tmp_path, 200)  # warm: imports, rules, the first history
    small = min(_seconds(tmp_path, 1500), _seconds(tmp_path, 1500))
    big = _seconds(tmp_path, 6000)
    assert big < 8 * small  # four times the rows: four times the time, with slack
    assert big / 6000 < 0.002  # 0.15 ms a row measured; ten times that is a fault


def test_memory_of_a_file_is_under_two_kib_a_row(tmp_path: Path) -> None:
    rows = 2000
    feed = _feed(tmp_path / "feed.csv", rows)
    rules = tmp_path / "rules.yml"
    rules.write_text(RULES, encoding="utf-8")
    scrapewatch.check(_feed(tmp_path / "warm.csv", 50), rules=rules, history=tmp_path / "warm")
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        scrapewatch.check(feed, rules=rules, history=tmp_path / "history")
        peak = tracemalloc.get_traced_memory()[1] - before
    finally:
        tracemalloc.stop()
    assert peak / rows < 2048  # about 0.7 KiB a row measured on a million rows
