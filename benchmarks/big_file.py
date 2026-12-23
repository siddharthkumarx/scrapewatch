#!/usr/bin/env python3
"""Time and memory of ``scrapewatch check`` on a big file. No network.

Writes a made-up shop feed as CSV (seven columns, three cleaned fields, a key: the feed of
``tests/perf/test_big_inputs.py``), checks it in a child process, and writes
``<out>/results.json`` with the seconds the check took and the peak memory of that process.
The feed and the history it wrote are deleted afterwards.

    python benchmarks/big_file.py --rows 100000 1000000 --out checks/results/<id>
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import scrapewatch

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


def write_feed(path: Path, rows: int) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["sku", "title", "brand", "price", "currency", "in_stock", "url"])
        for i in range(rows):
            out.writerow(
                [f"SKU-{i}", f"trail shoes no. {i}", "Senal", f"{20 + i % 70}.90", "USD", "true",
                 f"{HOST}/p/{i}?v=0"]
            )  # fmt: skip


def measure(rows: int, work: Path) -> dict[str, Any]:
    feed = work / f"feed-{rows}.csv"
    write_feed(feed, rows)
    (work / "rules.yml").write_text(RULES, encoding="utf-8")
    summary = work / f"summary-{rows}.json"
    cmd = [sys.executable, "-m", "scrapewatch", "check", str(feed), "--rules", "rules.yml",
           "--history", f"history-{rows}", "--json", str(summary)]  # fmt: skip
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    t0 = time.perf_counter()
    done = subprocess.run(cmd, cwd=work, capture_output=True, text=True, check=False)
    seconds = time.perf_counter() - t0
    peak_kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    run = json.loads(summary.read_text("utf-8"))
    result = {
        "rows": rows,
        "file_mib": round(feed.stat().st_size / 2**20, 1),
        "exit": done.returncode,
        "verdict": run["verdict"]["status"],
        "records": run["counts"]["records"],
        "seconds": round(seconds, 1),
        "ms_per_row": round(seconds * 1000 / rows, 3),
        # the peak of the largest child so far: sizes are measured smallest first
        "peak_rss_mib": round(peak_kib / 1024) if peak_kib > before else None,
    }
    feed.unlink()
    shutil.rmtree(work / f"history-{rows}", ignore_errors=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=int, nargs="+", default=[100_000, 1_000_000])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        results = [measure(rows, Path(tmp)) for rows in sorted(args.rows)]
    for r in results:
        print(json.dumps(r))
    out = {
        "started_at": started,
        "scrapewatch_version": scrapewatch.__version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "network": "none",
        "feed": "CSV, seven columns, three cleaned fields (title, price, url), key: url",
        "results": results,
    }
    (args.out / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0 if all(r["exit"] == 0 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
