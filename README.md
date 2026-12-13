<p align="center">
  <img src="docs/images/hero.svg" width="760" alt="Recorded run on quotes.toscrape.com, 8 Dec 2026. Runs 1 to 3 scrape pages 1-10, find 100 quotes and pass; the output is published. Run 4 asks for pages 8-17; from page 11 on, pages answer HTTP 200 with the usual title and no quotes. scrapewatch counts 30 records against a baseline of 100 and holds the run: Row count 30 is 70% below baseline 100. The live file keeps run 3's 100 quotes. Cost per 1,000 usable records: $0.000347 in run 4 and $0.000183 in run 3, at an assumed $0.80 per GB.">
</p>

<h1 align="center">scrapewatch</h1>

<p align="center"><b>scrapewatch is a free, open-source Python library and CLI that checks every scraper run: it labels block, challenge, captcha and rate-limit responses and names the vendor, holds a run whose rows drop or break your rules, cleans messy values and tells you what each usable record cost.</b></p>

<p align="center">
  <a href="https://pypi.org/project/scrapewatch/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/scrapewatch?style=flat&color=0B7468&label=PyPI"></a>
  <a href="https://github.com/siddharthkumarx/scrapewatch/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/siddharthkumarx/scrapewatch/ci.yml?branch=main&style=flat&label=CI"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-0B7468?style=flat"></a>
  <a href="docs/build-progress.md#milestone-log"><img alt="Coverage 98.8%" src="https://img.shields.io/badge/coverage-98.8%25-0B7468?style=flat"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-0B7468?style=flat"></a>
</p>

<p align="center">
  <a href="#install-scrapewatch">Install</a> ·
  <a href="#quick-start-in-60-seconds">Quick start</a> ·
  <a href="#what-a-real-run-looks-like">A real run</a> ·
  <a href="#features-block-page-detection-data-checks-cost-per-record">Features</a> ·
  <a href="#works-with-httpx-requests-playwright-scrapy-and-crawlee">Integrations</a> ·
  <a href="#battle-tested-on-real-sites">Battle test</a> ·
  <a href="#benchmarks-on-public-practice-sites">Benchmarks</a> ·
  <a href="#faq">FAQ</a>
</p>

scrapewatch sits between your scraper and its output. Every response is labelled (ok, block,
challenge, captcha, consent, login, rate limit, empty, error page), every record is checked
against your rules and against earlier runs, and the run ends with one verdict: **pass**,
**warn** or **hold**. A held run never replaces the last good output. It runs locally, needs
no server or account, and sends nothing anywhere except the alerts you set up.

## Why scrapers need monitoring

1. **Refusals and empty pages are saved as data.** A scraper that only stops on an exception
   keeps a 403 block page, a 429, or a page past the end of a catalogue that answers HTTP 200
   with nothing on it. In the battle run of 9 December 2026, 235 of 247 refusals came with an
   error status, which the guard labels (naming the vendor where it can); 119 of the 360 problem pages answered 2xx,
   96 of them empty pages, which the row count of the run catches better than any page label
   ([the numbers](#battle-tested-on-real-sites)).
2. **A bad run overwrites a good file.** A run that half worked (pages past the end of a
   catalogue, a changed layout, a rate limit) replaces yesterday's good output, and nobody
   notices until a customer does.
3. **Messy values break numbers quietly.** Prices arrive as `£51.77`, `1.299,00 €` or
   `1,299`; titles carry `&amp;` and mojibake. Guessing turns them into wrong numbers.
4. **Nobody knows what a usable record cost.** Retries, blocked pages and refetches of pages
   that did not change are all paid for, and the proxy bill does not say which.

## Install scrapewatch

```bash
pip install scrapewatch                 # the core: watch(), the CLI, checks, reports
pip install "scrapewatch[httpx]"        # with the httpx integration
pip install "git+https://github.com/siddharthkumarx/scrapewatch"   # the latest code on main
```

Python 3.11 to 3.14. The core needs four packages (pydantic, PyYAML, jsonschema, click).
Integrations are extras: `[httpx]`, `[requests]`, `[playwright]`, `[scrapy]`, `[crawlee]`,
`[parquet]`, or `[all]`.

**Until 0.2.0 is on PyPI.** `pip install scrapewatch` gives 0.1.0 (8 December 2026, guard
rules 2026.11.0, 33 rules). This page describes `main`, which will be released as 0.2.0 (guard
rules 2026.12.4, 40 rules; [CHANGELOG](CHANGELOG.md)); until then, install it from git as
above. Every battle number below was measured with rules newer than 0.1.0's. The only
battle run of the 0.1.0 rules is the first, smaller one (8 December 2026, 293 sites): false
alarms 3 of 617, problems caught 97 of 148 (65.5%)
([`proof/runs/battle-2026-12-08.json`](proof/runs/battle-2026-12-08.json)).

## Quick start in 60 seconds

Describe a good record in `rules.yml`:

```yaml
schema_version: 1
name: books
key: [url]
fields:
  title: {type: string, required: true, clean: [whitespace, html_entities]}
  price: {type: number, required: true, min: 0, clean: [price]}
  url:   {type: url, required: true, clean: [url]}
```

Wrap your scraper in `watch()`:

```python
import httpx
import scrapewatch
from scrapewatch.integrations import httpx as sw_httpx

with scrapewatch.watch("books", rules="rules.yml") as w:
    with httpx.Client(event_hooks=sw_httpx.hooks(w)) as client:
        for page in range(1, 6):
            r = client.get(f"https://books.toscrape.com/catalogue/page-{page}.html")
            for item in parse(r.text):  # your parser
                w.record_record(item)

print(w.verdict.status.value, w.report_path())  # pass / warn / hold, and the HTML report
```

Or check a file written by a scraper in any language:

```bash
scrapewatch check books.jsonl --rules rules.yml --promote-to data/books.jsonl
echo $?   # 0 pass, 1 warn, 2 hold, 3 error
```

`--promote-to` publishes the file when the run passes or warns (add `--hold-on-warn` to
publish on pass only); a held run leaves the last good file where it is. The full runnable version is [recipes/httpx_books](recipes/httpx_books/).

## What a real run looks like

On 8 December 2026 the December benchmark ([run files](checks/results/2026-12-08-benchmark/)) scraped
quotes.toscrape.com four times. Runs 1 to 3 read pages 1 to 10 and found 100
quotes each. Run 4 asked for pages 8 to 17; the site has 10 pages, so pages 11 to 17 answered
HTTP 200 with the usual title and no quotes. scrapewatch held run 4 (“Row count 30 is 70% below baseline 100.”) and the live
file kept run 3's 100 quotes. The same files through `scrapewatch check`:

<p align="center">
  <img src="docs/images/terminal.svg" width="760" alt="Terminal output of scrapewatch check from the recorded run 2026-12-08-benchmark (checks/results/2026-12-08-benchmark/log.txt). First: scrapewatch · quotes · PASS /   All checks passed. / records 100 · usable 100 · duplicates 0 · schema invalid 0 · flagged values 0 / findings: hold 0 · warn 0 · info 0 / live: promoted to benchmarks/output/held/live/quotes.jsonl / summary: benchmarks/output/held/cli/run-3.json / report: benchmarks/output/held/cli/run-3.html / summary: benchmarks/output/held/cli/run-3.json Then: scrapewatch · quotes · HOLD /   Row count 30 is 70% below baseline 100. / records 30 · usable 30 · duplicates 0 · schema invalid 0 · flagged values 0 / findings: hold 0 · warn 0 · info 0 /   hold batch.row_count: Row count 30 is 70% below baseline 100. / live: held; last good run 6016395e from 2026-12-08T14:55:24.555030+00:00 is still live at benchmarks/output/held/live/quotes.jsonl / summary: benchmarks/output/held/cli/run-4.json / report: benchmarks/output/held/cli/run-4.html / summary: benchmarks/output/held/cli/run-4.json">
</p>

Each run also writes a one-file HTML report. This is the report of the held run, as the
run wrote it ([HTML](checks/results/2026-12-08-benchmark/benchmarks/output/held/reports/quotes/2026-12-08T14-55-18_b92aa9cf.html)):

<p align="center">
  <img src="docs/images/report.png" width="760" alt="The HTML report of the held run (quotes.toscrape.com, 8 Dec 2026): verdict HOLD. What this means: Row count 30 is 70% below baseline 100; do not use this output, the last good output should stay live; compared with 3 earlier passing runs. Responses: 10, all labelled ok (pages with content), 13.0 KB downloaded. Data checks: 30 records, 30 usable, 0 duplicates, 0 failed the schema; batch.row_count hold, expected baseline 100.">
</p>

## Features: block page detection, data checks, cost per record

- **Response guard.** Labels every response `ok`, `block`, `challenge`, `captcha`,
  `consent`, `login`, `rate_limit`, `empty`, `redirect`, `error_page` or `error`, and names the
  vendor: 40 rules in 0.2.0 (33 in 0.1.0) for Cloudflare, Akamai, DataDome, HUMAN, Imperva,
  Kasada, AWS WAF, F5, the reCAPTCHA, hCaptcha and Turnstile widgets, plus generic rules, each
  with a test fixture ([docs/guard-rules.md](docs/guard-rules.md)). On real sites it is strong
  where the refusal carries an error status and weak on pages that answer 2xx: see
  [the battle numbers](#battle-tested-on-real-sites).
- **Data checks and the publish gate.** Field rules or JSON Schema per record; row count,
  coverage, distribution drift, x100 unit errors, currency mismatch and duplicates per batch,
  against the median of earlier passing runs. A held run never replaces the live file: in the
  recorded run, 30 records against a baseline of 100
  were held and the live file kept 100.
- **Fix-or-flag cleaning.** Price, number, date, whitespace, HTML entities, tags, mojibake
  and URL cleaners change a value only when there is one reading, and count every change; a
  value with two readings (`1,299`) is flagged, never guessed. `watch()` keeps the cleaned
  values; `scrapewatch check` reports the fixes and publishes the file as it was written. In the December recipe runs
  they cleaned the price of each of 100 books (200 fixes: the value, and the currency each
  price adds) and 500 numbers on 250 countries.
- **Cost meter.** Measured compressed bytes per response, priced per GB, per request or per
  browser minute for each proxy label, and divided by usable records: $0.000229 per 1,000
  usable records on books.toscrape.com at an assumed $0.80/GB. Retries, failed and blocked
  responses and unchanged refetches are broken out as waste.
- **Waste cutter (opt-in).** A Playwright route blocker (images, fonts, media, 32 tracker
  hosts, your allowlist first), compression headers, conditional requests and in-run URL
  dedupe: 36.9% to 68.7% fewer bytes per page load in the December run.
- **Reports.** One static HTML file per run with no scripts or external assets, plus the run
  as JSON (shown above).
- **Alerts.** Webhook (HMAC-SHA256 signed), Slack, Telegram and email, for the verdicts you
  choose (hold by default), using only the standard library.
- **Exit codes.** `scrapewatch check` exits `0` pass, `1` warn, `2` hold, `3` error, so cron
  and CI can stop on a bad run: the held check of the December run exited 2.

<p align="center">
  <img src="docs/images/pipeline.svg" width="640" alt="A scraper written with httpx, requests, Playwright, Scrapy or Crawlee (or any language through the CLI) sends its responses and records to scrapewatch, which guards every response, checks every record and the batch against history, cleans values (fix or flag), meters bytes and cost per 1,000 usable records, and gates the output: published on pass, the last good output kept on hold. It writes history to SQLite, a JSON summary and an HTML report, exits 0, 1, 2 or 3 (pass, warn, hold, error), and can send alerts.">
</p>

## Works with httpx, requests, Playwright, Scrapy and Crawlee

One line wires scrapewatch into each client; nothing else in your scraper changes. Every
integration measures the compressed bytes on the wire and never breaks a request: if
monitoring fails, it counts the error and the scraper carries on.

**httpx** (sync or async):

```python
client = httpx.Client(event_hooks=sw_httpx.hooks(w, proxy="datacenter"))
```

**requests**:

```python
from scrapewatch.integrations import requests as sw_requests

session = requests.Session()
sw_requests.mount(session, w, proxy="residential")
```

**Playwright**, with the optional waste cutter:

```python
from scrapewatch.integrations import playwright as sw_pw
from scrapewatch.waste import install_route_blocker

context = browser.new_context()
sw_pw.attach(context, w)
install_route_blocker(context, w)  # skips images, fonts, media and trackers; counts the bytes saved
```

**Scrapy** (`settings.py`):

```python
EXTENSIONS = {"scrapewatch.integrations.scrapy.ScrapewatchExtension": 0}
DOWNLOADER_MIDDLEWARES = {"scrapewatch.integrations.scrapy.ScrapewatchDownloaderMiddleware": 900}
ITEM_PIPELINES = {"scrapewatch.integrations.scrapy.ScrapewatchPipeline": 1000}
SCRAPEWATCH_RULES = "rules.yml"
```

**Crawlee for Python**:

```python
from scrapewatch.integrations import crawlee as sw_crawlee

crawler = BeautifulSoupCrawler(http_client=sw_crawlee.http_client(w))
sw_crawlee.attach(crawler, w)
```

**Any language**: write CSV, JSONL or Parquet and run `scrapewatch check`.

Runnable recipes on public practice sites, each run live on 8 December 2026:

| Recipe | Site | Verdict | Records (usable) | Responses | Wire bytes |
|---|---|---|---|---|---|
| [httpx_books](recipes/httpx_books/) | books.toscrape.com, 5 pages | pass | 100 (100) | 5 | 28,584 |
| [playwright_quotes](recipes/playwright_quotes/) | quotes.toscrape.com/js/, 3 pages | pass | 30 (30) | 15 | 175,198 |
| [scrapy_scrapethissite](recipes/scrapy_scrapethissite/) | scrapethissite.com, 1 page | pass | 250 (250) | 2 | 14,165 |
| [any_language](recipes/any_language/) | books.toscrape.com, 3 pages | pass | 60 (60) | none (a file check) | none |

Run summaries and reports: [recipes/README.md](recipes/README.md).

## Battle-tested on real sites

<p align="center">
  <img src="docs/images/battle.svg" width="760" alt="Battle run of 9 Dec 2026 on 989 public sites: false alarms 0.04% (1 of 2335 pages that were fine), problems caught 71.7% (258 of 360 pages that were empty, refused or broken); 2,695 pages scored, rules 2026.12.1.">
</p>

A GitHub Actions workflow scheduled for every Sunday reads up to four public pages (the home
page, the listing, a path that does not exist, and the page past the last listing page on
sites with pages) on each of 1,000 sites: 28 practice and demo sites, 200 stores on Shopify,
WooCommerce, BigCommerce or Magento, 220 JavaScript-heavy sites, 250 public data sources and
publishers, 302 sites behind a bot defence. The 4 runs so far were started by hand; none was
a scheduled Sunday run. Each page is read twice, by scrapewatch over plain httpx and by a
plain browser, and the pair decides what the page truly was; scrapewatch's label is then
scored against it. robots.txt is checked for every URL, one request every 2 seconds per
host, and a refused host is left alone for the rest of the run. Method, truth table and
rules: [docs/battle.md](docs/battle.md). Every run, with 95% intervals: [proof/](proof/).

Run of 9 December 2026, rules 2026.12.1
([`proof/runs/battle-2026-12-09-r2.json`](proof/runs/battle-2026-12-09-r2.json), [workflow
run](https://github.com/siddharthkumarx/scrapewatch/actions/runs/48312174083)); intervals
are 95% Wilson intervals:

- **False alarms: 0.04%** (95% interval 0.01–0.24%). 1 of 2,335 pages that were fine got a
  problem label.
- **Problems caught: 71.7%** (66.8–76.1%). 258 of 360 pages that were empty, refused or
  broken got a label of the right kind (rate limits 122 of 122 (97–100%), empty pages 8 of
  96 (4.3–15.6%, under 200 cases), captchas 68 of 71 (88.3–98.6%, under 200 cases),
  challenges 27 of 28 (82.3–99.4%, under 200 cases), blocks 25 of 26 (81.1–99.3%, under 200
  cases), error pages 6 of 12 (25.4–74.6%), redirects 0 of 3 (0–56.1%), login walls 2 of 2
  (34.2–100%)). Any refusal label counts for a refusal; how often it is the exact one is
  below.
- **Fine pages:** 803 of the 2,335 were probes of a path that does not exist, where ok,
  error page and empty all count as right; on the 1,532 pages with content, false alarms 1
  (0.01–0.37%). No product, article or detail page is read.
- **Beside a status-only check:** five lines that read nothing but the status code (2xx ok;
  404 and 410 error page; 401 login; 429 rate limit; 5xx error page; any other status block)
  catch 240 of 360 (66.7%; 61.6–71.3%) with 5 false alarms of 2,335. The guard caught 19
  problem pages the status code alone missed, and missed 1 it caught.
- **By status code:** problem pages with an error status, 239 of 241 caught (99.2%;
  97–99.8%); problem pages that answered 2xx, 19 of 119 (16%; 10.5–23.6%). 96 of those 119
  were empty pages (most of them a listing past its last page that still answers 200): the
  response label alone rarely catches those; a listing's expected item count (the configured
  mode) or a run's row-count check is meant to.
- **Rate limits:** 122 of the 360 problem pages (33.9%) were HTTP 429, which any scraper
  sees; without them the guard caught 136 of 238 (57.1%; 50.8–63.3%).
- **Exact label:** a refusal counts as caught when it gets any refusal label (block,
  challenge, captcha or rate limit); the exact label matched for captchas 32 of 71,
  challenges 22 of 28, blocks 23 of 26, rate limits 121 of 122.
- **Not yet a fresh measure:** rules 2026.12.1 were made from the misses of the run of 9
  December 2026 on the same sites, the same day, so these rates partly measure the pages the
  rules were fixed on. The next weekly run, read after the rules were fixed, gives the first
  rates the rules were not made from.
- **Counted:** 2,695 pages scored on 989 of 1,000 sites reached; 9 pages wait for review, 30
  were skipped by robots.txt and 529 were not read after a refusal; Actions time 181.9
  minutes.
- **Before the fixes it led to:** the first run on this site list, on 9 December 2026 with
  rules 2026.12.0
  ([`proof/runs/battle-2026-12-09.json`](proof/runs/battle-2026-12-09.json)): false alarms
  0.4% (10 of 2,301; 95% interval 0.24–0.8%), problems caught 71.4% (262 of 367;
  66.6–75.8%), empty pages 8 of 93 (4.4–16.1%), redirects 0 of 3 (0–56.1%). The problem
  pages differ from run to run, so the runs compare label by label:
  [docs/battle.md](docs/battle.md#runs) and [proof/](proof/).
- **The same run re-scored with rules 2026.12.2:** its stored features labelled again and
  its truths decided again with the newer rules and truth table, no page read again
  ([`proof/rescored/battle-2026-12-09-r2.json`](proof/rescored/battle-2026-12-09-r2.json); a
  re-scored stored run, not a new run): false alarms 0.04% (1 of 2,347; 95% interval
  0.01–0.24%), problems caught 73.9% (264 of 357; 69.2–78.2%). With the listing's item count
  given, as a user who knows the listing sets it (the configured mode): problems caught
  96.4% (344 of 357; 93.9–97.9%), false alarms 0.04% (1 of 2,347). Label by label:
  [docs/battle.md](docs/battle.md#re-scored-stored-runs).

## Benchmarks on public practice sites

Measured on 8 December 2026 through GitHub Actions against public practice sites and three
small independent Shopify stores, robots.txt checked for every URL. Full tables, method and
caveats: [docs/benchmarks.md](docs/benchmarks.md); raw files:
[`checks/results/2026-12-08-benchmark/`](checks/results/2026-12-08-benchmark/).

| Site | Guard: pages labelled correctly | Waste cutter: fewer bytes per page load (Playwright, median of 3) | Cost per 1,000 usable records (httpx, assumed $0.80/GB) |
|---|---|---|---|
| books.toscrape.com | 11 of 11 `ok` | 66.8% (336,936 → 111,878 bytes) | $0.000229 (100 records) |
| quotes.toscrape.com | 6 of 6 `ok` | 50.7% (118,077 → 58,267 bytes) | not measured (browser target only) |
| webscraper.io | 9 of 9 `ok` | 68.7% (949,416 → 297,231 bytes) | $0.00130 (18 records) |
| scrapethissite.com | 1 of 1 `ok` | not measured (no browser target) | $0.0000383 (250 records) |
| Shopify store, grooming | 7 of 7 `ok` | 36.9% (4,034,154 → 2,545,146 bytes) | $0.000279 (65 records) |
| Shopify store, broth and soup | 7 of 7 `ok` | 47.1% (5,501,608 → 2,912,257 bytes) | $0.000517 (88 records) |
| Shopify store, snacks | 13 of 13 `ok` | 61.0% (7,665,533 → 2,992,629 bytes) | $0.000457 (15 records) |

- **Response guard:** all 54 responses on the 7 sites (18 distinct URLs; repeat loads count
  again; 27 of them on the three stores) were labelled `ok`, which is what they were: no false
  alarm. All were fine pages, so this shows nothing about catching problems.
- **Waste cutter:** blocking images, fonts, media and trackers cut 36.9% to 68.7% of the
  bytes a page load moved.
- **Compressed bytes:** the bytes on the wire were 4.0 to 17.0 times smaller than the
  decoded pages, so pricing by decoded size would overstate cost by that much. A browser
  load of the same catalogue page moved 59 times (books.toscrape.com) and 98 times
  (webscraper.io) the bytes of an httpx fetch.
- **Overhead:** `record_response` with a 64 KiB page and the guard on took 1.095 ms (p50);
  with the guard off, 0.040 ms; checking a 10-field record, 0.087 ms
  ([perf.json](checks/results/2026-12-08-benchmark/benchmarks/output/perf.json)).
  That is a typical page. A 64 KiB page built to make the guard's patterns slow (the hostile
  pages of the 11 Dec audit) costs at most 6.2 ms in 0.2.0 (measured in the build sandbox,
  13 Dec 2026), and a test holds each under 0.25 s; the audit measured 2.2 to 4.6 s of CPU for
  such pages in 0.1.0's guard.

The first run of the same benchmark, on 7 November 2026, is kept in
[docs/benchmarks.md](docs/benchmarks.md#history-run-of-7-november-2026).

## scrapewatch vs Spidermon, Great Expectations and wafw00f

| | scrapewatch | Spidermon | Great Expectations, pandera, Soda | scrapy-contracts | wafw00f | Paid bandwidth savers |
|---|---|---|---|---|---|---|
| Works without Scrapy | Yes | No (Scrapy only) | Yes | No | Yes | Yes |
| Labels every response (block, captcha, empty) | Yes | No | No | No | Names the WAF vendor | No |
| Checks records against rules | Yes | Yes | Yes | Per callback, offline | No | No |
| Compares a run with earlier runs | Yes | Through stats monitors | Yes (data in a warehouse or frame) | No | No | No |
| Keeps the last good output when a run fails | Yes | No | Through your pipeline | No | No | No |
| Cost per usable record | Yes | No | No | No | No | No |
| Sends no requests of its own | Yes | Yes | Yes | No (fetches the `@url`) | No (sends probes) | No (it is the proxy) |
| Licence | MIT | BSD-3-Clause | Apache-2.0, MIT; Soda Core 4.x proprietary | BSD-3-Clause | BSD-3-Clause | Proprietary |

Spidermon is the better fit for a Scrapy-only team that wants custom monitor classes, and
scrapewatch's Scrapy extension can run next to it. Great Expectations, pandera and Soda are
the better fit for data already in a warehouse or a data frame. The survey behind this table
is in [docs/decisions.md](docs/decisions.md#2-survey-prior-art).

## What scrapewatch never does

- **No bypass.** It never tries to get past a block, challenge or login, and its rules and
  docs never explain how.
- **No CAPTCHA solving**, and no calls to CAPTCHA-solving services.
- **No IP or proxy rotation around blocks.** The proxy label you give is used for cost only.
- **No page bodies.** Page bodies are never stored, cookies are kept as names only, and
  secret-looking headers and URL parameters (tokens, keys, sessions, signatures) are
  redacted. The rest of a URL is kept as it is, so an email address or phone number in a
  URL is stored with it. `keep_values: 0` keeps no record values at all.
- **No telemetry.** No phone-home, no update checks, no account.

## FAQ

**Does scrapewatch get my scraper past blocks or CAPTCHAs?**
No. It tells you what answered (a block, a challenge, a captcha, an empty page) so you can
stop, slow down or ask for access; what to do is your decision.

**Will it slow my scraper down?**
Barely: on a GitHub Actions runner the guard added 1.1 ms per 64 KiB page (p50) and 0.04 ms with the guard off, and a 10-field record took 0.09 ms to check (8 Dec 2026, [perf.json](checks/results/2026-12-08-benchmark/benchmarks/output/perf.json)). A page built to be slow costs at most a few milliseconds in 0.2.0; in 0.1.0 it can cost seconds, so use 0.2.0 if you scrape pages you do not trust. Monitoring errors are counted, never raised, so a fault in scrapewatch does not stop your scraper.

**Do I need Python for my scraper?**
No. Write CSV, JSONL or Parquet from any language and run `scrapewatch check`; the exit code
(0 pass, 1 warn, 2 hold, 3 error) can stop a cron job or a CI step.

**Where does my data go?**
Nowhere. History is one SQLite file on your disk (`.scrapewatch/` by default), reports are
static HTML files, and scrapewatch makes no network calls except the alerts you configure.

**How is the cost per 1,000 usable records worked out?**
Measured compressed bytes per response times your price per GB (or per request, or per
browser minute) for that proxy label, divided by the records that passed every check, times
1,000. Blocks, retries and empty pages raise it, which is the point.

**How does it recognise a block or captcha page?**
From the response's status, header names, cookie names, title and short text markers,
matched against a versioned rules file (40 rules in 0.2.0, 33 in 0.1.0) and one test fixture per rule. It
never sends requests of its own to find out.

**Can I use it with Spidermon?**
Yes. The Scrapy extension, middleware and pipeline only record and check; they never close
the spider, so they run next to Spidermon's monitors.

## Contributing a guard rule

New guard rules are the most useful contribution: when you meet a block or challenge page
that scrapewatch labels `ok`, save it, run `scrapewatch guard features` on it, and add a rule
with a fixture. [CONTRIBUTING.md](CONTRIBUTING.md) has the five steps. Bugs and ideas go in
[issues](https://github.com/siddharthkumarx/scrapewatch/issues).

Security reports: please use private reporting ([SECURITY.md](SECURITY.md)). Code of
conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Licence: [MIT](LICENSE). To cite
scrapewatch, use [CITATION.cff](CITATION.cff).

## See also

- [scrapeplanner](https://pypi.org/project/scrapeplanner/) plans the cheapest polite method
  before you scrape (feeds, APIs, robots.txt, rate); scrapewatch watches the runs after.
- [ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor), a
  live price monitor by the same author.

Want monitored data feeds run for you? SteadyData: https://steadydata.co · hello@steadydata.co

---

<p align="center">Built and maintained by Siddharth Kumar, Founder of SteadyData · <a href="https://steadydata.co">https://steadydata.co</a></p>
