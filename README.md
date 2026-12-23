<h1 align="center">scrapewatch</h1>

<p align="center"><b>A free, open-source Python library and CLI that checks every scraper run: it labels block, captcha and rate-limit responses by vendor, holds a run whose rows fall by half or break your rules in more than a fifth of the records, cleans messy values and shows what each usable record cost.</b></p>

<p align="center">
  <a href="#battle-tested-on-real-sites"><img alt="Newest battle run: share of problem pages caught, share of false alarms, and the date" src="https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Fsiddharthkumarx%2Fscrapewatch%2Fmain%2Fproof%2FREADME.md&search=Battle%20runs%20from%20.*%20to%20%28%5B%5E%3A%5D%2B%29%3A%20false%20alarms%20%28%5B%5E%20%5D%2B%29.*problems%20caught%20%28%5B%5E%20%5D%2B%29&replace=%243%20of%20problem%20pages%20caught%2C%20%242%20false%20alarms%2C%20%241&label=battle%20test&color=0B7468"></a>
  <a href="https://pypi.org/project/scrapewatch/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/scrapewatch?style=flat&color=0B7468&label=PyPI"></a>
  <a href="https://github.com/siddharthkumarx/scrapewatch/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/siddharthkumarx/scrapewatch/ci.yml?branch=main&style=flat&label=CI"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-0B7468?style=flat"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-0B7468?style=flat"></a>
</p>

<p align="center">
  <img src="docs/images/hero.svg" width="480" alt="Recorded run on quotes.toscrape.com, 8 Dec 2026. Runs 1 to 3 scrape pages 1-10, find 100 quotes and pass; the output is published. Run 4 asks for pages 8-17; from page 11 on, pages answer HTTP 200 with the usual title and no quotes. scrapewatch counts 30 records against a baseline of 100 and holds the run: Row count 30 is 70% below baseline 100. The live file keeps run 3's 100 quotes. Cost per 1,000 usable records: $0.000347 in run 4 and $0.000183 in run 3, at an assumed $0.80 per GB.">
</p>

## Install scrapewatch

```bash
pip install scrapewatch                 # the core: watch(), the CLI, checks, reports
pip install "scrapewatch[httpx]"        # with the httpx integration
pip install "git+https://github.com/siddharthkumarx/scrapewatch"   # the latest code on main
```

Python 3.11 to 3.14. The core needs four packages (pydantic, PyYAML, jsonschema, click);
with what those need, a plain install brings twelve.
Integrations are extras: `[httpx]`, `[requests]`, `[playwright]`, `[scrapy]`, `[crawlee]`,
`[parquet]`, or `[all]`.

**Until 0.3.0 is on PyPI.** `pip install scrapewatch` gives 0.2.0 (17 December 2026, guard
rules 2026.12.4, 40 rules). This page describes `main`, which will be released as 0.3.0 (guard
rules 2026.12.5, 55 rules; [CHANGELOG](CHANGELOG.md)); until then, install it from git as
above. Every battle number below was measured with the rules of 0.2.0; the rules of 0.3.0
have not been through a battle run yet.

## Quick start in 60 seconds

Describe a good record in `rules.yml` (`scrapewatch init` writes a longer starter file, and a
`scrapewatch.yml` with the settings):

```yaml
schema_version: 1
name: books
key: [url]
fields:
  title: {type: string, required: true, clean: [whitespace, html_entities]}
  price: {type: number, required: true, min: 0, clean: [price]}
  url:   {type: url, required: true, clean: [url]}
```

Wrap your scraper in `watch()`. This block needs `pip install "scrapewatch[httpx]"` and runs
as it stands; `parse` is where your own parser goes:

```python
import json
import re

import httpx
import scrapewatch
from scrapewatch.integrations import httpx as sw_httpx

ITEM = re.compile(
    r'<h3><a href="([^"]+)" title="([^"]+)">.*?<p class="price_color">([^<]+)</p>', re.S
)


def parse(html, page_url):  # your parser
    for href, title, price in ITEM.findall(html):
        yield {"title": title, "price": price, "url": str(httpx.URL(page_url).join(href))}


with scrapewatch.watch("books", rules="rules.yml") as w:
    with (
        httpx.Client(event_hooks=sw_httpx.hooks(w)) as client,
        open("books.jsonl", "w", encoding="utf-8") as out,
    ):
        for page in range(1, 6):
            url = f"https://books.toscrape.com/catalogue/page-{page}.html"
            try:
                r = client.get(url)
            except httpx.RequestError as exc:
                sw_httpx.record_error(w, exc)  # a timeout never reaches the hooks
                continue
            for item in parse(r.text, url):
                w.record_record(item)
                out.write(json.dumps(item) + "\n")

print(w.verdict.status.value, w.report_path())  # pass / warn / hold, and the HTML report
```

Read `w.verdict` after the `with` block: inside it the run has not finished, and the verdict
is a hold that says so.

Or check a file written by a scraper in any language (the block above wrote `books.jsonl`):

```bash
scrapewatch check books.jsonl --rules rules.yml --promote-to data/books.jsonl
echo $?   # 0 pass, 1 warn, 2 hold, 3 error
```

`--promote-to` publishes the file when the run passes or warns (add `--hold-on-warn` to
publish on pass only); a held run leaves the last good file where it is. Write the scraper's
output to another path than the live one: a file written straight to the live path is live
before anything checked it, and `scrapewatch check` refuses to "promote" a file onto itself.
The full runnable version is [recipes/httpx_books](recipes/httpx_books/).

Six things a first run does not say by itself:

- **The first three runs are compared with nothing.** Row count, coverage and drift are
  measured against earlier runs, and the summary says "Not compared with earlier runs" until
  three runs have passed. Until then only your rules decide: a rule such as
  `batch: {row_count: {min_rows: 50}}` holds a short file from the first run on.
- **Only fields your rules name are compared with history.** Without `fields:` every field is.
- **Earlier runs are kept in `.scrapewatch/` in the folder the command starts in.** A
  scheduled job that starts somewhere else finds no earlier run there. Name the folder:
  `--history DIR`, or `SCRAPEWATCH_HISTORY__PATH`. A file that would replace a published one
  while the history there does not know the run that is live is held, and the run names the
  folder.
- **A held run stays held until the data or the rules change.** When the change is real (the
  site did shrink by 60%), widen that rule, or start a new baseline with `--name`.
- **The file is published as you wrote it.** Cleaning (`£51.77` read as 51.77) is done for
  the check; `--promote-to` copies your file byte for byte.
- **`echo $?`** is `echo %ERRORLEVEL%` in cmd and `$LASTEXITCODE` in PowerShell. On Windows,
  save rules and data files as UTF-8, and run the recipes' `run.sh` in Git Bash or WSL;
  scrapewatch is tested on Linux only so far.

<sub>Built by Siddharth Kumar, Founder of [SteadyData](https://steadydata.co). SteadyData is a founder-led e-commerce price and stock monitoring service for DTC brands, Shopify stores and online retailers. [Want this for your competitors?](https://steadydata.co/contact/)</sub>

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

## What it does

- **Response guard.** Labels every response (ok, block, challenge, captcha, consent, login,
  rate limit, empty, redirect, error page, error) and names the vendor: 55 rules in 0.3.0
  (40 in 0.2.0), each with a test fixture: a summary of what a page holds, never a page
  ([docs/guard-rules.md](docs/guard-rules.md)).
- **Data checks and the publish gate.** Your field rules per record, and row count, coverage,
  drift, unit and scale errors, currency mismatch and duplicates per run, against the median
  of earlier passing runs. A held run never replaces the last good file.
- **Fix-or-flag cleaning.** A value changes only when there is one reading. `1,299` has two,
  so it is flagged, never guessed.
- **Cost meter.** Measured compressed bytes, priced per GB, request or browser minute and
  divided by the usable records. Retries and blocked pages show up as waste. The prices are
  yours to set in `scrapewatch.yml`; until you do, the cost is 0.
- **Waste cutter (opt-in).** Blocks images, fonts, media and trackers in Playwright: 36.9% to
  68.7% fewer bytes per page load in the December benchmark.
- **Reports, alerts, exit codes.** One HTML file and one JSON per run; webhook, Slack,
  Telegram and email from `watch()` runs (`scrapewatch check` sends no alert: act on its exit
  code); exit `0` pass, `1` warn, `2` hold, `3` error for cron and CI. Those are the codes of
  `scrapewatch check`: `guard classify` prints its label and exits 0 whatever the label, and
  `rules validate` exits 1 for a file that is not valid.

<p align="center">
  <img src="docs/images/pipeline.svg" width="640" alt="A scraper written with httpx, requests, Playwright, Scrapy or Crawlee (or any language through the CLI) sends its responses and records to scrapewatch, which guards every response, checks every record and the batch against history, cleans values (fix or flag), meters bytes and cost per 1,000 usable records, and gates the output: published on pass, the last good output kept on hold. It writes history to SQLite, a JSON summary and an HTML report, exits 0, 1, 2 or 3 (pass, warn, hold, error), and can send alerts.">
</p>

It works with **httpx, requests, Playwright, Scrapy and Crawlee**, one line each, and with any
language through `scrapewatch check`: [docs/integrations.md](docs/integrations.md) has the code
and four runnable [recipes](recipes/). Every feature in detail, and the problems each one is
for: [docs/features.md](docs/features.md).

## Battle-tested on real sites

<p align="center">
  <img src="docs/images/battle.svg" width="760" alt="Battle run of 20 Dec 2026 on 987 public sites: false alarms 0.04% (1 of 2329 pages that were fine), problems caught 71.2% (245 of 344 pages that were empty, refused or broken); 2,673 pages scored, rules 2026.12.4.">
</p>

A GitHub Actions workflow scheduled for every Sunday reads up to four public pages (the home
page, the listing, a path that does not exist, and the page past the last listing page on
sites with pages) on each of 1,000 sites: 28 practice sites made for testing scrapers, 200
stores on Shopify, WooCommerce, BigCommerce or Magento, 220 JavaScript-heavy sites, 250
public data sources and publishers, 302 sites behind a bot defence. Each page is read twice,
by scrapewatch over plain httpx and by a plain browser, and the pair decides what the page
truly was; scrapewatch's label is then scored against it. robots.txt is checked for every
URL, one request every 2 seconds per host, and a refused host is left alone for the rest of
the run. Method, truth table and rules: [docs/battle.md](docs/battle.md). Every run, with
95% intervals: [proof/](proof/).

Run of 20 December 2026, rules 2026.12.4
([`proof/runs/battle-2026-12-20.json`](proof/runs/battle-2026-12-20.json), [workflow
run](https://github.com/siddharthkumarx/scrapewatch/actions/runs/50613128267)); intervals
are 95% Wilson intervals:

- **False alarms: 0.04%** (95% interval 0.01–0.24%). 1 of 2,329 pages that were fine got a
  problem label.
- **Problems caught: 71.2%** (66.2–75.8%). 245 of 344 pages that were empty, refused or
  broken got a label of the right kind (rate limits 102 of 102 (96.4–100%), empty pages 10
  of 101 (5.5–17.3%, under 200 cases), captchas 69 of 70 (92.3–99.8%, under 200 cases),
  blocks 27 of 27 (87.5–100%, under 200 cases), challenges 26 of 27 (81.7–99.3%, under 200
  cases), error pages 9 of 13 (42.4–87.3%), login walls 2 of 2 (34.2–100%), redirects 0 of 2
  (0–65.8%)). Any refusal label counts for a refusal; how often it is the exact one is
  below.
- **Fine pages:** 813 of the 2,329 were probes of a path that does not exist, where ok,
  error page and empty all count as right; on the 1,516 pages with content, false alarms 1
  (0.01–0.37%). No product, article or detail page is read.
- **Beside a status-only check:** five lines that read nothing but the status code (2xx ok;
  404 and 410 error page; 401 login; 429 rate limit; 5xx error page; any other status block)
  catch 223 of 344 (64.8%; 59.6–69.7%) with 6 false alarms of 2,329. The guard caught 22
  problem pages the status code alone missed, and missed 0 it caught.
- **By status code:** problem pages with an error status, 223 of 224 caught (99.6%;
  97.5–99.9%); problem pages that answered 2xx, 22 of 120 (18.3%; 12.4–26.2%). 101 of those
  120 were empty pages (most of them a listing past its last page that still answers 200):
  the response label alone rarely catches those; a listing's expected item count (the
  configured mode) or a run's row-count check is meant to.
- **Rate limits:** 102 of the 344 problem pages (29.6%) were HTTP 429, which any scraper
  sees; without them the guard caught 143 of 242 (59.1%; 52.8–65.1%).
- **Exact label:** a refusal counts as caught when it gets any refusal label (block,
  challenge, captcha or rate limit); the exact label matched for captchas 32 of 70,
  challenges 22 of 27, blocks 25 of 27, rate limits 101 of 102.
- **Counted:** 2,673 pages scored on 987 of 1,000 sites reached; 28 pages wait for review,
  34 were skipped by robots.txt and 529 were not read after a refusal; Actions time 169.3
  minutes.
- **Left out before any run:** 417 candidate sites whose Terms name automated access are not
  on the list, so every rate here describes sites that do not forbid it. Sites that forbid
  it may well refuse more often; no run here can say.
- **Before the fixes it led to:** the first run on this site list, on 9 December 2026 with
  rules 2026.12.0
  ([`proof/runs/battle-2026-12-09.json`](proof/runs/battle-2026-12-09.json)): false alarms
  0.4% (10 of 2,301; 95% interval 0.24–0.8%), problems caught 71.4% (262 of 367;
  66.6–75.8%), empty pages 8 of 93 (4.4–16.1%), redirects 0 of 3 (0–56.1%). The problem
  pages differ from run to run, so the runs compare label by label:
  [docs/battle.md](docs/battle.md#runs) and [proof/](proof/).

## Benchmarks

On 8 December 2026, on four public practice sites and three small Shopify stores, robots.txt
checked for every URL: all 54 responses were fine pages and all were labelled `ok`; checking a
64 KiB page took 1.095 ms (p50); books.toscrape.com cost $0.000229 per 1,000 usable records at
an assumed $0.80/GB. All tables, method and caveats:
[docs/benchmarks.md](docs/benchmarks.md). How it compares with Spidermon, Great Expectations,
wafw00f and others: [docs/comparison.md](docs/comparison.md).

## What scrapewatch never does

- **No bypass.** It never tries to get past a block, challenge or login, and its rules and
  docs never explain how.
- **No CAPTCHA solving**, and no calls to CAPTCHA-solving services.
- **No IP or proxy rotation around blocks.** The proxy label you give is used for cost only.
- **No page bodies.** Page bodies are never stored, cookies are kept as names only, and
  secret-looking headers and URL parameters (tokens, keys, sessions, signatures) are
  redacted, and an email address in a URL becomes `[email]`. The rest of a URL is kept as
  it is, so a phone number or a name in a URL is stored with it. With `keep_values: 0` in the rules no text value of a record is
  kept: findings carry counts only, and history holds a hash where it would hold a field's
  most common values (numbers are kept as quantiles, as always).
- **No telemetry.** No phone-home, no update checks, no account.

## FAQ

**Does scrapewatch get my scraper past blocks or CAPTCHAs?**
No. It tells you what answered (a block, a challenge, a captcha, an empty page) so you can
stop, slow down or ask for access; what to do is your decision.

**Will it slow my scraper down?**
Barely: 1.1 ms per 64 KiB page with the guard on, 0.04 ms with it off (measured on
8 December 2026 with the rules of 0.2.0; with the rules of 0.3.0 the same page takes 11 to
15% longer on one machine, and the test allows 4.5 ms). A file costs about 0.15 ms and
0.7 KiB of memory a row: a million rows took two and a half minutes and 756 MiB
([the run](checks/results/2026-12-23-big-file/results.json)). Monitoring errors are
counted, never raised, so a fault in scrapewatch does not stop your scraper. Use 0.2.0 or
later, not 0.1.0, for pages you do not trust: [why](docs/features.md#overhead).

**What does `ok` not tell me?**
That the page is the one you wanted. `ok` means nothing in the answer says it was refused,
empty or broken. An honest 404 is `ok` (your scraper sees the status), and so are a page of
another country, an old copy from a cache and a wall whose words the rules do not know:
[the list](docs/guard-rules.md#what-the-guard-does-not-judge). With Playwright the guard
reads the document as the server sent it, before scripts run, so an app shell that only
scripts fill in is labelled `empty`.

**What does `pass` not tell me?**
That the data is right. `pass` means your rules were kept and the run looks like the runs
before it, within limits you can read and change: rows that fall by up to 20% pass, by 20%
to 50% warn, and a warning publishes unless you add `--hold-on-warn`. One record in five may
break a field rule before the run is held (`verdict.rule_break_hold_pct`). Nothing is
compared on the first three runs. A file whose records are all new, a file that is the copy
of an earlier run, and a web page where a value belongs are warnings, not holds. A wrong
value that keeps every rule and sits inside the range of earlier runs is not seen at all.

**Do I need Python for my scraper?**
No. Write CSV, JSONL or Parquet from any language and run `scrapewatch check`.

**Where does my data go?**
Nowhere. History is one SQLite file on your disk (`.scrapewatch/` in the folder the command
starts in, by default), reports are
static HTML files, and scrapewatch makes no network calls except the alerts you configure.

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
  live price monitor by the same author ([see it live](https://steadydata.co/live-data/)).
