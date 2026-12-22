# Benchmarks

Two runs of the same benchmark, both through the checks workflow on GitHub Actions
(ubuntu-latest, Python 3.12.16), on the same sites. The README quotes the newer run, of
8 December 2026; the run of 7 November 2026 is kept below as history. Pages change, so the
two differ somewhat; every number is copied from the committed results of its run.

Sites: books.toscrape.com, quotes.toscrape.com, webscraper.io/test-sites/e-commerce/static,
scrapethissite.com/pages/simple/, and three independent Shopify stores, named
`shopify-store-a.invalid` to `shopify-store-c.invalid` here. Since 9 December 2026 public
files name practice sites only (docs/battle.md, "Public and private"): the stores' names
were replaced in this page and in the committed results (file contents and folder names;
every number unchanged), and the original files are in the private battle vault. User agent
`scrapewatch-benchmark/0.1 (+https://github.com/siddharthkumarx/scrapewatch)`. The scripts
are `benchmarks/run_benchmark.py` and `benchmarks/held_run.py`; each request is in the
history of `checks/request.yml`.

## Run of 8 December 2026

From 14:51 to 14:55 UTC, request commit f0b3561, results committed in f33ce27. Files:

- [`checks/results/2026-12-08-benchmark/benchmarks/output/results.json`](../checks/results/2026-12-08-benchmark/benchmarks/output/results.json) (sections a to c, and `robots`),
- [`checks/results/2026-12-08-benchmark/benchmarks/output/perf.json`](../checks/results/2026-12-08-benchmark/benchmarks/output/perf.json) (section d),
- [`checks/results/2026-12-08-benchmark/benchmarks/output/held/`](../checks/results/2026-12-08-benchmark/benchmarks/output/held/) (section e: `results.json`, each run's report and JSON summary, and the `scrapewatch check` reports in `cli/`),
- [`checks/results/2026-12-08-benchmark/benchmarks/output/runs/`](../checks/results/2026-12-08-benchmark/benchmarks/output/runs/) (one JSON summary per benchmark run),
- [`checks/results/2026-12-08-benchmark/log.txt`](../checks/results/2026-12-08-benchmark/log.txt) and [`meta.json`](../checks/results/2026-12-08-benchmark/meta.json) (output and exit codes; the only non-zero exit is 2, from the held `scrapewatch check` of section e).

New in this run: every URL was checked against its host's robots.txt before it was fetched
(`benchmarks/robots_gate.py`). All 18 benchmark URLs and all 40 URLs of the held run were
allowed (`robots` in each `results.json`).

### (a) Bytes before and after the waste cutter (Playwright)

Method as in the first run (section (a) of the history below): 3 loads without and 3 with
the route blocker per page, alternating, fresh browser context each time; medians of the
measured `wire_bytes`. Every load is in `results.json` under `playwright[].loads`.

| Site (page) | Before (bytes) | After (bytes) | Measured saving | Requests before → after | Blocked | Blocker's estimate (bytes) | Estimate ÷ measured |
|---|---|---|---|---|---|---|---|
| books.toscrape.com (catalogue page 1) | 336,936 | 111,878 | 225,058 (66.8%) | 31 → 10 | 22 | 1,044,480 | 4.64 |
| quotes.toscrape.com/js/ | 118,077 | 58,267 | 59,810 (50.7%) | 7 → 5 | 2 | 122,880 | 2.05 |
| webscraper.io (laptops, page 1) | 949,416 | 297,231 | 652,185 (68.7%) | 18 → 8 | 6 | 379,160 | 0.58 |
| shopify-store-a.invalid (home) | 4,034,154 | 2,545,146 | 1,489,008 (36.9%) | 256 → 228 | 27 | 1,266,532 | 0.85 |
| shopify-store-b.invalid (home) | 5,501,608 | 2,912,257 | 2,589,351 (47.1%) | 324 → 283 | 59 | 2,872,320 | 1.11 |
| shopify-store-c.invalid (home) | 7,665,533 | 2,992,629 | 4,672,904 (61.0%) | 460 → 377 | 98 | 3,086,448 | 0.66 |

The blocker cut 36.9% to 68.7% of the bytes. Its own per-run estimate was 4.64 times the
measured saving on books.toscrape.com and 2.05 times on quotes.toscrape.com, within 15% on
shopify-store-a.invalid and shopify-store-b.invalid, and too low on webscraper.io (0.58) and
shopify-store-c.invalid (0.66); as in November, treat it as an order of magnitude. The webscraper.io
page moved 949,416 bytes before the blocker in this run against 2,208,506 in November: the
page itself changed (18 requests per load now, 34 then). On shopify-store-c.invalid the three loads
without the blocker never reached network idle and were measured 3 seconds after the load
event (`network_idle: false`); with the blocker all three did.

### (b) Guard results per site

| Site | Documents | Labels |
|---|---|---|
| books.toscrape.com | 11 | ok 11 |
| scrapethissite.com | 1 | ok 1 |
| webscraper.io | 9 | ok 9 |
| shopify-store-a.invalid | 7 | ok 7 |
| shopify-store-b.invalid | 7 | ok 7 |
| shopify-store-c.invalid | 13 | ok 13 |
| quotes.toscrape.com | 6 | ok 6 |

Every document labelled `ok`, as expected (`guard_non_ok` is empty): 54 responses on 18
distinct URLs, repeat loads counted again, 27 of them on the three stores. All were fine
pages, so this shows no false alarm and says nothing about catching problems.

### (c) Cost per usable record (httpx)

One scrape per site with the httpx hooks and `compression_headers()`, priced under each label
of an assumed cost model: direct $0/GB, datacenter $0.8/GB, residential $8/GB (assumed
prices, not a quote; `cost_model` in `results.json`). USD per 1,000 usable records, 3
significant figures (full precision in `httpx[].cost`).

| Site | Requests | Wire bytes (measured) | Decoded bytes | Decoded ÷ wire | Records (usable) | Verdict | Direct | Datacenter | Residential |
|---|---|---|---|---|---|---|---|---|---|
| books.toscrape.com (5 pages) | 5 | 28,578 | 257,073 | 9.0 | 100 (100) | pass | $0 | $0.000229 | $0.00229 |
| scrapethissite.com (1 page) | 1 | 11,960 | 203,361 | 17.0 | 250 (250) | pass | $0 | $0.0000383 | $0.000383 |
| webscraper.io (3 pages) | 3 | 29,205 | 117,100 | 4.0 | 18 (18) | pass | $0 | $0.00130 | $0.0130 |
| shopify-store-a.invalid (products.json) | 1 | 22,669 | 223,253 | 9.8 | 65 (65) | pass | $0 | $0.000279 | $0.00279 |
| shopify-store-b.invalid (products.json) | 1 | 56,918 | 467,386 | 8.2 | 88 (88) | pass | $0 | $0.000517 | $0.00517 |
| shopify-store-c.invalid (products.json) | 1 | 8,567 | 43,268 | 5.1 | 15 (15) | pass | $0 | $0.000457 | $0.00457 |

Wire bytes were 4.0 to 17.0 times smaller than the decoded bodies, so pricing by decoded size
would overstate these costs by that factor. The same catalogue page in a browser (section a,
without the blocker) moved 59 times the bytes of its httpx fetch on books.toscrape.com
(336,936 against 28,578 / 5 per page) and 98 times on webscraper.io (949,416 against
29,205 / 3).

### (d) Overhead on the runner

`tests/perf/test_overhead.py` in the same request, without coverage: 2,000 generated calls per
path, p50 per call (`perf.json`).

| Path | p50 on the runner | Budget | Test limit (3× slack) |
|---|---|---|---|
| `record_response`, 64 KiB HTML body, guard on, history batched | 1.095 ms | 1.5 ms | 4.5 ms |
| `record_response`, guard off | 0.040 ms | 0.15 ms | 0.45 ms |
| `record_record`, 10 fields, 3 normalizers | 0.087 ms | 0.2 ms | 0.6 ms |
| `record_record`, JSON Schema (10 fields) | 0.077 ms | 0.5 ms | 1.5 ms |
| Flush queue, 200 events | 285,478 bytes (1.39 KiB per event) | 2 KiB per event | 1 MiB |

Every path is within its budget on this runner, the 64 KiB guard path included (1.536 ms on
the November runner; the code of that path did not change, docs/decisions.md D25). Scraping
pages of 64 KiB, the guard adds about 1.1 ms per response; with the guard off, about 0.04 ms.

### (e) A held run (quotes.toscrape.com)

`benchmarks/held_run.py`: four scrapes of quotes.toscrape.com with httpx, `watch()` and the
publish gate, rules in `benchmarks/quotes_rules.yml`, cost at the assumed datacenter price
of $0.8/GB. The site has 10 pages of 10 quotes; run 4 asks for pages 8 to 17 to record what
happens when a scraper reads past the end of a catalogue.

| Run | Pages | Responses (guard labels) | Records (usable) | Verdict | Output | Live file after | Cost per 1,000 usable records |
|---|---|---|---|---|---|---|---|
| 1 | 1-10 | 10 (ok 10) | 100 (100) | pass | promoted | 100 records | $0.000183 |
| 2 | 1-10 | 10 (ok 10) | 100 (100) | pass | promoted | 100 records | $0.000183 |
| 3 | 1-10 | 10 (ok 10) | 100 (100) | pass | promoted | 100 records | $0.000183 |
| 4 | 8-17 | 10 (ok 10) | 30 (30) | **hold** | held | 100 records | $0.000347 |

In run 4, pages 11 to 17 answered HTTP 200 with the usual title ("Quotes to Scrape"), 3,050
bytes each against 9,943 to 11,393 for pages 8 to 10, and no quotes. The response guard
labelled them `ok`: they are ordinary pages with text, not block or challenge pages. The
batch check caught the run: "Row count 30 is 70% below baseline 100." (the baseline is the
median of runs 1 to 3). The publish gate held the run, so the live file still held run 3's
100 quotes, and the cost per 1,000 usable records nearly doubled, because the empty pages
were paid for too.

The same four files through `scrapewatch check` (the CLI path, its own history): runs 1 to 3
passed and were promoted (exit 0); run 4 printed `scrapewatch · quotes · HOLD`, the same
reason, "live: held; last good run 6016395e ... is still live", and exited 2 (`log.txt`).

## History: run of 7 November 2026

The first benchmark (build item 24), through the checks workflow on GitHub Actions (ubuntu-latest, Python 3.12.16), on
2026-11-07 from 16:04 to 16:09 UTC, at commit 21fd5a6 (the request commit; the code is that
of 73c3a0f). Every number below is copied from the committed results:

- `checks/results/2026-11-07-benchmark/benchmarks/output/results.json` (sections a to c),
- `checks/results/2026-11-07-benchmark/benchmarks/output/perf.json` (section d),
- `checks/results/2026-11-07-benchmark/benchmarks/output/runs/` (one JSON summary per run),
- `checks/results/2026-11-07-benchmark/log.txt` and `meta.json` (output and exit codes).

The script is `benchmarks/run_benchmark.py`; the request is in the history of
`checks/request.yml`. Sites: books.toscrape.com, quotes.toscrape.com/js/,
webscraper.io/test-sites/e-commerce/static, scrapethissite.com/pages/simple/, and three
independent Shopify stores (shopify-store-a.invalid, shopify-store-b.invalid, shopify-store-c.invalid,
robots.txt checked for every path fetched). User agent
`scrapewatch-benchmark/0.1 (+https://github.com/siddharthkumarx/scrapewatch)`. These are
measurements of one run on one day; pages change, so a rerun will differ somewhat.

### (a) Bytes before and after the waste cutter (Playwright)

Each page was loaded 6 times in a fresh browser context: 3 times without the route blocker and
3 times with it (default `BlockPolicy`: images, media, fonts and listed tracker hosts),
alternating. Bytes are the sum of `wire_bytes` over every request Playwright reported for the
load (measured: `responseBodySize + responseHeadersSize`). The table shows medians; every load
is in `results.json` under `playwright[].loads`.

| Site (page) | Before (bytes) | After (bytes) | Measured saving | Requests before → after | Blocked | Blocker's estimate (bytes) |
|---|---|---|---|---|---|---|
| books.toscrape.com (catalogue page 1) | 336,944 | 111,932 | 225,012 (66.8%) | 31 → 10 | 22 | 1,044,480 |
| quotes.toscrape.com/js/ | 118,083 | 58,284 | 59,799 (50.6%) | 7 → 5 | 2 | 122,880 |
| webscraper.io (laptops, page 1) | 2,208,506 | 466,519 | 1,741,987 (78.9%) | 34 → 17 | 13 | 846,269 |
| shopify-store-a.invalid (home) | 3,801,066 | 2,466,866 | 1,334,200 (35.1%) | 245 → 218 | 27 | 1,266,877 |
| shopify-store-b.invalid (home) | 5,419,195 | 2,824,134 | 2,595,061 (47.9%) | 297 → 254 | 59 | 2,872,320 |
| shopify-store-c.invalid (home) | 7,562,852 | 2,972,557 | 4,590,295 (60.7%) | 443 → 355 | 97 | 3,099,262 |

How to read it:

- The measured saving is the difference between the two medians, so it is real bytes. The
  blocker's estimate is what scrapewatch reports in a single run, where nothing unblocked is
  there to compare with (`waste.bytes_saved_estimate`: the run's median size per resource
  type, else the fixed table in docs/architecture.md 11.3). Against the measured saving, the
  estimate was 4.6 times too high on books.toscrape.com (small thumbnails against the 45 KiB
  image default) and 2.1 times on quotes.toscrape.com, within 11% on shopify-store-a.invalid and
  shopify-store-b.invalid, and too low on webscraper.io (0.49 of the measured saving) and
  shopify-store-c.invalid (0.68), where blocked fonts and images also stop what they would have
  loaded. Treat it as an order of magnitude; the report labels it an estimate.
- The three loads of each mode were close (such as 336,924 to 336,968 bytes before on
  books.toscrape.com), so the medians are stable for this run.
- Requests that failed (cancelled or refused third-party requests) happened with and without
  the blocker; the blocker did not add any (shopify-store-c.invalid: 16 to 18 per load before, 9 or
  10 after). On shopify-store-a.invalid and shopify-store-c.invalid some loads never reached network idle
  (polling beacons); those loads were measured 3 seconds after the load event
  (`network_idle: false` in `results.json`).
- The blocker blocks only what its policy says. Shops still load their scripts and
  stylesheets; a stricter policy (`resource_types` with `script`) would save more and break
  more.

### (b) Guard results per site

The label of every document response in the run: the httpx scrapes and the 6 Playwright
loads per site (`results.json`, `guard` and `guard_non_ok`).

| Site | Documents | Labels |
|---|---|---|
| books.toscrape.com | 11 | ok 11 |
| quotes.toscrape.com | 6 | ok 6 |
| webscraper.io | 9 | ok 9 |
| scrapethissite.com | 1 | ok 1 |
| shopify-store-a.invalid | 7 | ok 7 |
| shopify-store-b.invalid | 7 | ok 7 |
| shopify-store-c.invalid | 13 | ok 13 |

All expected `ok`, all `ok` (`guard_non_ok` is empty). A trial run before this one was not
clean: iframes (ad, consent and payment frames) were judged as pages, and one shop page was
labelled `captcha` because its 64 KiB guard window held only inline script. Both were fixed
before this run (commit 4e576b3; docs/incidents.md, 2026-11-07). Sub-resources are judged too
but are not documents: shopify-store-c.invalid had two 403 responses from third-party hosts
labelled `block` (such as `runs/pw-shopify-store-c.invalid-after-0/2026-11-07T16-07-55_ce5db550.json`, `counts.by_label`);
they are not the page, and the verdict's blocked share counts documents only.

### (c) Cost per usable record (httpx)

One scrape per site with the httpx hooks and `compression_headers()`; records cleaned and
checked against data rules (title, price, url; for scrapethissite.com name, population,
area). The run's measured events were then priced under each label of an assumed cost model:
direct $0/GB, datacenter $0.8/GB, residential $8/GB (assumed prices, not a quote; `cost_model` in
`results.json`). Costs in USD per 1,000 usable records, rounded to 3 significant figures
(full precision in `httpx[].cost`).

| Site | Requests | Wire bytes (measured) | Decoded bytes | Records (usable) | Verdict | Direct | Datacenter | Residential |
|---|---|---|---|---|---|---|---|---|
| books.toscrape.com (5 pages) | 5 | 28,607 | 257,073 | 100 (100) | pass | $0 | $0.000229 | $0.00229 |
| scrapethissite.com (1 page) | 1 | 11,905 | 203,361 | 250 (250) | pass | $0 | $0.0000381 | $0.000381 |
| webscraper.io (3 pages) | 3 | 27,772 | 113,812 | 18 (18) | pass | $0 | $0.00123 | $0.0123 |
| shopify-store-a.invalid (products.json) | 1 | 23,744 | 236,109 | 68 (68) | pass | $0 | $0.000279 | $0.00279 |
| shopify-store-b.invalid (products.json) | 1 | 60,137 | 522,742 | 99 (99) | pass | $0 | $0.000486 | $0.00486 |
| shopify-store-c.invalid (products.json) | 1 | 8,561 | 43,267 | 15 (15) | pass | $0 | $0.000457 | $0.00457 |

Wire bytes are compressed bytes off the network plus a header estimate (docs/architecture.md
11.3), which is why they are 4 to 17 times smaller than the decoded bodies here: pricing by
decoded size would overstate these costs by that factor. A plain HTTP scrape of these sites
costs fractions of a cent per 1,000 records. The same catalogue page in a browser (section a,
without the blocker) moved 59 times the bytes of its httpx fetch on books.toscrape.com
(336,944 against 28,607 / 5 per page) and 239 times on webscraper.io (2,208,506 against
27,772 / 3), which is where proxy money goes.

### (d) Overhead on the runner

`tests/perf/test_overhead.py` (docs/architecture.md 15) in the same request, without coverage:
2,000 generated calls per path, p50 per call (`perf.json`).

| Path | p50 on the runner | Budget | Test limit (3× slack) |
|---|---|---|---|
| `record_response`, 64 KiB HTML body, guard on, history batched | 1.536 ms | 1.5 ms | 4.5 ms |
| `record_response`, guard off | 0.066 ms | 0.15 ms | 0.45 ms |
| `record_record`, 10 fields, 3 normalizers | 0.128 ms | 0.2 ms | 0.6 ms |
| `record_record`, JSON Schema (10 fields) | 0.111 ms | 0.5 ms | 1.5 ms |
| Flush queue, 200 events | 284,828 bytes (1.39 KiB per event) | 2 KiB per event | 1 MiB |

The 64 KiB guard path is 2% over its budget on this runner (within the test's limit). The
overhead work in commit aef0f0f (docs/architecture.md 15) brought it near the budget; most of
the remaining time is searching the 64 KiB window for the rule markers and stripping tags. Scraping pages
of 64 KiB or more, the guard adds about 1.5 ms per response; with the guard off, under 0.1 ms.
