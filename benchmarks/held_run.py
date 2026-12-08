#!/usr/bin/env python3
"""A real held run, recorded for the README (build item 26). Runs only through checks.yml.

Four scrapes of quotes.toscrape.com with httpx, ``watch()`` and the publish gate:

* runs 1 to 3 ask for pages 1 to 10 (the whole site, 100 quotes): they pass and become the
  baseline;
* run 4 asks for pages 8 to 17. The site has 10 pages, so pages 11 to 17 answer HTTP 200 with
  the usual title and no quotes: pages that look fine and hold nothing. The run is held, and
  the live file keeps run 3's output.

Each run's scraped quotes are also written to ``<out>/runs/run-<n>.jsonl`` so the request can
check the same files with ``scrapewatch check`` (the CLI path). Writes ``<out>/results.json``
(per run: every page with status, title, guard label and quotes found; verdict, reasons, gate
result and cost) and each run's report and JSON summary under ``<out>/reports/``. The quotes
themselves are not kept as artifacts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from parsel import Selector
from robots_gate import RobotsGate

import scrapewatch
from scrapewatch.checks.rules import load_data_rules
from scrapewatch.config import Settings
from scrapewatch.integrations import httpx as sw_httpx
from scrapewatch.waste import compression_headers

USER_AGENT = "scrapewatch-benchmark/0.1 (+https://github.com/siddharthkumarx/scrapewatch)"
PAGE = "https://quotes.toscrape.com/page/{n}/"
RUNS = [range(1, 11), range(1, 11), range(1, 11), range(8, 18)]
RULES = load_data_rules(Path(__file__).with_name("quotes_rules.yml"))
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)


def settings(out: Path) -> Settings:
    """History and reports under ``out``; assumed prices (direct $0, datacenter $0.8/GB)."""
    return Settings.model_validate(
        {
            "name": "quotes",
            "history": {"path": str(out / "history")},
            "report_dir": str(out / "reports"),
            "cost": {
                "currency": "USD",
                "default_proxy": "datacenter",
                "proxies": {"direct": {"per_gb": 0.0}, "datacenter": {"per_gb": 0.8}},
            },
        }
    )


def parse(html: str) -> list[dict[str, Any]]:
    """Text, author and tags of each quote on a page."""
    sel = Selector(text=html)
    return [
        {
            "text": q.css("span.text::text").get(""),
            "author": q.css("small.author::text").get(""),
            "tags": q.css("a.tag::text").getall(),
        }
        for q in sel.css("div.quote")
    ]


def scrape(out: Path, n: int, pages: range, robots: RobotsGate) -> dict[str, Any]:
    gate = scrapewatch.PublishGate(out / "data" / "quotes.jsonl")
    rows: list[dict[str, Any]] = []
    raw = out / "runs" / f"run-{n}.jsonl"
    raw.parent.mkdir(parents=True, exist_ok=True)
    with (
        scrapewatch.watch("quotes", rules=RULES, settings=settings(out)) as w,
        gate.stage(w.run.run_id) as staging,
        staging.open("w", encoding="utf-8") as live_out,
        raw.open("w", encoding="utf-8") as raw_out,
        httpx.Client(
            event_hooks=sw_httpx.hooks(w, proxy="datacenter"),
            headers={"user-agent": USER_AGENT, **compression_headers()},
            timeout=30,
        ) as client,
    ):
        for page in pages:
            url = PAGE.format(n=page)
            if not robots.allowed(url):
                continue
            try:
                r = client.get(url)
            except httpx.RequestError as exc:
                sw_httpx.record_error(w, exc)
                rows.append({"url": url, "error": type(exc).__name__})
                continue
            quotes = parse(r.text) if r.status_code == 200 else []
            for item in quotes:
                raw_out.write(json.dumps(item, ensure_ascii=False) + "\n")
                rec = w.record_record(item)
                live_out.write(json.dumps(rec.data if rec else item, ensure_ascii=False) + "\n")
            m = TITLE_RE.search(r.text)
            rows.append(
                {
                    "url": url,
                    "status": r.status_code,
                    "title": m.group(1).strip() if m else None,
                    "body_bytes": len(r.content),
                    "quotes": len(quotes),
                }
            )
            time.sleep(0.5)  # be gentle
    promoted = gate.promote(w.run.run_id, w.verdict)
    run = w.run
    live = out / "data" / "quotes.jsonl"
    live_lines = sum(1 for _ in live.open(encoding="utf-8")) if live.exists() else 0
    return {
        "run": n,
        "pages": f"{pages.start}-{pages.stop - 1}",
        "run_id": run.run_id,
        "started_at": run.started_at.isoformat(),
        "page_rows": rows,
        "verdict": run.verdict.status.value,
        "reasons": run.verdict.reasons,
        "promoted": promoted,
        "live_file_records_after": live_lines,
        "responses": run.counts.responses,
        "labels": run.counts.by_label,
        "records": run.counts.records,
        "usable_records": run.counts.usable_records,
        "wire_bytes": run.counts.wire_bytes,
        "bytes_source": run.counts.by_bytes_source,
        "cost_total": run.cost.total,
        "cost_per_1000_usable_records": run.cost.per_1000_usable_records,
        "currency": run.cost.currency,
        "report": str(Path(run.report_path).relative_to(out)) if run.report_path else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--out", type=Path, default=Path("benchmarks/output/held"))
    args = ap.parse_args(argv)
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    robots = RobotsGate(USER_AGENT)
    results: dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "user_agent": USER_AGENT,
        "site": "quotes.toscrape.com",
        "runs": [],
    }
    for n, pages in enumerate(RUNS, 1):
        print(f"run {n}: pages {pages.start}-{pages.stop - 1}", flush=True)
        row = scrape(out, n, pages, robots)
        results["runs"].append(row)
        print(
            f"  {row['verdict']}; promoted {row['promoted']}; records {row['records']} "
            f"(usable {row['usable_records']}); live file {row['live_file_records_after']} "
            f"records; {row['currency']} {row['cost_per_1000_usable_records']} per 1,000 usable",
            flush=True,
        )
        for reason in row["reasons"]:
            print(f"    - {reason}", flush=True)
    results["robots"] = robots.checks
    results["finished_at"] = datetime.now(timezone.utc).isoformat()
    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
