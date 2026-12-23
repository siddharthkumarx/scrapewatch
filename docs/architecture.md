# scrapewatch architecture

This document is the contract the builder implements. Where it and the code disagree, the
code is wrong until this document is changed on purpose (with a note in docs/decisions.md).
Decision references (D1, D2, ...) point at docs/decisions.md.

Contents

1. Overview and principles
2. Core data model
3. Public API and the 5-minute path
4. Package layout, import rules, dependencies
5. Configuration
6. Response guard and the guard rules YAML
7. Data rules YAML
8. Checks engine and verdict logic
9. Publish gate
10. Cleaning
11. Cost model
12. History store
13. Report, JSON summary, CLI, alerts
14. Failure policy
15. Overhead budget
16. Privacy and security
17. Compatibility and versioning
18. Benchmarks and sites

---

## 1. Overview and principles

scrapewatch sits beside a scraper and answers four questions after every run:

1. Did the pages we saved actually contain data, or blocks, challenges, consent walls and
   empty shells? (response guard)
2. Is the data right, compared with the schema and with the last good runs? (checks, verdict)
3. What did we change while cleaning it, and what could we not safely fix? (cleaning)
4. What did the run cost, and what did we pay for that bought nothing? (cost meter, waste)

Then it does two things: it writes a report a client can read, and it keeps the last good
output live when a run should not ship (publish gate).

Principles: detection and measurement only (D2); monitoring fails open, publishing fails
closed (D4); nothing changes silently (D8); no telemetry (D13); every number in a report is
measured and labelled with how (D10, D14).

Data flow for one run:

```
integration ──► Watch.record_response(url, status, headers, body, bytes, proxy, ...)
                   │  extract features ─► guard.classify ─► GuardResult
                   │  redact headers/url, cookie names only
                   │  cost.price_event ─► event.cost
                   └─► ResponseEvent ─► history (batched)
integration ──► Watch.record_record(item)
                   │  clean (fix-or-flag) ─► Fixes, Findings
                   │  schema / field / cross checks ─► Findings, usable
                   └─► Record ─► counts, field stats ─► history
Watch.finish() ──► batch checks vs baseline ─► Findings
                   verdict (pass/warn/hold) ─► cost + waste breakdown
                   summary.json, report.html ─► history.finish_run ─► alerts
PublishGate ─────► promote on pass (or warn), hold otherwise
```

---

## 2. Core data model

Implemented in `src/scrapewatch/models.py` (pydantic v2, `extra="forbid"`). `schema_version`
is 1. A breaking change bumps it and adds a migration (section 12). Pinned by
`tests/test_models.py`.

### 2.1 ResponseEvent

One request/response pair as an integration saw it. No body is stored, ever.

```json
{
  "schema_version": 1,
  "event_id": "3f2c9d8e5a0b4c1d9e8f7a6b5c4d3e2f",
  "run_id": "9a1b2c3d4e5f60718293a4b5c6d7e8f9",
  "ts": "2026-11-05T14:12:03.412Z",
  "url": "https://books.toscrape.com/catalogue/page-2.html",
  "final_url": null,
  "method": "GET",
  "domain": "books.toscrape.com",
  "status": 200,
  "elapsed_ms": 184.2,
  "wire_bytes": 12874,
  "body_bytes": 51233,
  "bytes_source": "measured",
  "resource_type": "document",
  "proxy": "datacenter",
  "attempt": 1,
  "retry_of": null,
  "headers": {"content-type": "text/html; charset=utf-8", "server": "nginx", "content-encoding": "gzip"},
  "cookie_names": ["sessionid"],
  "guard": {"label": "ok", "vendor": null, "rule_id": null, "confidence": 0.0, "signals": []},
  "cache": {"conditional": false, "unchanged": false, "deduped": false},
  "error": null,
  "integration": "httpx",
  "cost": 0.0000077,
  "monitor_error": null
}
```

Field notes:

- `wire_bytes` is what crossed the network for the response (compressed body plus an estimate
  of headers); `body_bytes` is the decoded body length. `bytes_source` says how `wire_bytes`
  was obtained (section 11.3).
- `resource_type` is one of document, xhr, script, stylesheet, image, font, media, other.
  HTTP-client integrations always report document unless the caller says otherwise.
- `attempt` starts at 1; a retry carries `attempt: 2` and `retry_of: <first event_id>`.
  Integrations can pass `meta={"retry_times": n}` (attempt is n + 1) or
  `meta={"request_key": k}`, a stable id of one logical request: a repeated key becomes the
  next attempt with `retry_of` set to the first attempt's event.
  `meta={"body_seen": False}` says the body was never read (a streamed response closed
  unread): the guard then judges only status, headers, cookies, URLs and content type, so
  the missing body is not mistaken for an empty page (section 6.1).
- `headers` is the allow-listed, redacted subset (section 16). `cookie_names` are names only.
- `guard.label` is one of ok, block, challenge, captcha, consent, login, rate_limit, empty,
  redirect, error_page, error, unknown.
- `error` is set for transport failures (timeout, DNS, TLS); `status` is then null and
  `guard.label` is `error`.
- `monitor_error` is set when a hook failed while building the event; the event is still
  stored with whatever was known.

### 2.2 Record

```json
{
  "schema_version": 1,
  "record_id": "c0ffee...",
  "run_id": "9a1b...",
  "source_event_id": "3f2c...",
  "data": {"title": "A Light in the Attic", "price": 51.77, "currency": "GBP", "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"},
  "findings": [],
  "fixes": [
    {"field": "price", "normalizer": "price", "before": "£51.77", "after": 51.77},
    {"field": "title", "normalizer": "whitespace", "before": "  A Light in the Attic ", "after": "A Light in the Attic"}
  ],
  "usable": true,
  "dedupe_key": "sha256:4b0c..."
}
```

`usable` is false when the record failed schema validation, has a finding of severity hold,
or is a duplicate (the later copy). Only usable records count in cost per usable record.
`unchanged` (optional, default false; added in item 22 within schema_version 1) marks an item
from a page the conditional cache found unchanged: it counts in records, usable records and
the row count, adds to `counts.unchanged_records`, and is left out of the changed-share check
(section 8.2), because it cannot have changed.

### 2.3 Finding

```json
{
  "finding_id": "a1...",
  "run_id": "9a1b...",
  "scope": "record",
  "ref": "c0ffee...",
  "check": "field.range",
  "severity": "warn",
  "field": "price",
  "message": "price 125000 is above max 100000",
  "observed": 125000,
  "expected": {"max": 100000},
  "rule_id": null
}
```

`scope` is response, record, batch or run; `ref` is the event_id, record_id or null. `check`
is a dotted id from a fixed vocabulary (section 8.4). `rule_id` is set for guard findings
(the YAML rule) and cross rules.

### 2.4 Run (also the JSON summary)

```json
{
  "schema_version": 1,
  "run_id": "9a1b...",
  "name": "books",
  "started_at": "2026-11-05T14:12:00Z",
  "finished_at": "2026-11-05T14:14:31Z",
  "status": "finished",
  "integration": "httpx",
  "scrapewatch_version": "0.1.0",
  "rules_version": "2026.11.0",
  "config_hash": "7c1e3a",
  "counts": {
    "responses": 1052, "document_responses": 1052, "bad_documents": 3,
    "by_label": {"ok": 1049, "empty": 2, "error": 1},
    "by_status": {"200": 1051, "null": 1},
    "retries": 3, "records": 1000, "usable_records": 998, "duplicates": 2, "schema_invalid": 0,
    "rule_breaking_records": 2,
    "findings_by_severity": {"info": 4, "warn": 3, "hold": 0},
    "fixes_by_normalizer": {"price": 1000, "whitespace": 412},
    "flags": 0, "monitor_errors": 0, "wire_bytes": 13891022
  },
  "cost": {
    "currency": "USD", "total": 0.0111,
    "by_domain": {"books.toscrape.com": 0.0111},
    "by_proxy": {"datacenter": 0.0111},
    "by_resource_type": {"document": 0.0111},
    "browser_minutes": 0.0, "browser_cost": 0.0, "api_requests": 0, "api_cost": 0.0,
    "usable_records": 998, "per_usable_record": 0.0000111, "per_record": 0.0000111,
    "per_1000_usable_records": 0.0111, "per_1000_records": 0.0111
  },
  "waste": {
    "bytes_by_resource_type": {"document": 13891022},
    "retry_requests": 3, "retry_bytes": 38000, "retry_cost": 0.00003,
    "failed_requests": 3, "failed_bytes": 2100, "failed_cost": 0.0000017,
    "unchanged_refetch_requests": 0, "unchanged_refetch_bytes": 0, "unchanged_refetch_cost": 0.0,
    "blockable_requests": 0, "blockable_bytes": 0, "blockable_cost": 0.0,
    "total_waste_cost": 0.0000317,
    "blocked_requests": 0, "bytes_saved_estimate": 0, "deduped_requests": 0, "conditional_hits": 0
  },
  "verdict": {
    "status": "warn",
    "reasons": ["2 records (0.2%) were duplicates", "3 retries cost $0.00003"],
    "counts": {"hold": 0, "warn": 2, "info": 4},
    "thresholds": {"blocked_share_warn_pct": 2.0, "blocked_share_hold_pct": 20.0},
    "baseline_runs": ["8b...", "7a...", "6c..."]
  },
  "findings": [],
  "report_path": ".scrapewatch/reports/books/2026-11-05T14-12-00_9a1b2c3d.html",
  "overhead_ms_p50": 0.21,
  "overhead_ms_p95": 0.48
}
```

`findings` on the Run holds batch- and run-scope findings only; record findings stay on
records (and in history as counts plus a few values). `evidence` (added in item 11, renamed
before 0.1.0) holds them:
`{"findings": [{check, field, severity, count, values}], "fixes": [{normalizer, field,
count, values: [{before, after}]}]}`, ordered hold, warn, info, then by count. At most
`keep_values` (rules.yml, default 3) values are kept per kind; strings longer than 200 characters
are cut and URLs are redacted (section 16). The report renders it without the records.

### 2.5 Verdict

`status` pass | warn | hold, `reasons` as plain sentences (these go in alerts and the report
header), `counts` of findings by severity, `thresholds` actually used, `baseline_runs` ids.

---

## 3. Public API and the 5-minute path

Everything below is importable from `scrapewatch` unless a module path is given.

### 3.1 watch()

```python
@contextmanager
def watch(
    name: str = "default",
    *,
    rules: str | Path | DataRules | None = None,  # rules.yml, or a DataRules object
    config: str | Path | None = None,      # scrapewatch.yml (cost model, history, alerts)
    settings: Settings | None = None,      # programmatic alternative to config
    integration: str = "manual",
) -> Iterator[Watch]
```

```python
class Watch:
    run: Run
    settings: Settings
    def start(self) -> None
    def record_response(self, url, *, status, headers=None, body=None, wire_bytes=None,
                        body_bytes=None, bytes_source="unknown", final_url=None, method="GET",
                        elapsed_ms=None, resource_type="document", proxy=None, attempt=1,
                        retry_of=None, error=None, meta=None) -> ResponseEvent | None
    def record_record(self, data, *, source_event_id=None, unchanged=False) -> Record | None
    def finish(self, *, crashed: bool = False) -> Run
    verdict: Verdict                      # property
    def report_path(self) -> Path | None
    def add_browser_seconds(self, seconds, *, domain=None) -> None   # browser time (11.2)
    def add_blocked(self, count=1, *, bytes_saved_estimate=0) -> None   # waste cutter (11.3)
    def add_deduped(self, count=1) -> None   # requests skipped by RunDedupe (waste cutter)
    def monitor_error(self, where, exc) -> None   # integrations count their own failures
```

Five-minute path with httpx:

```python
import httpx, scrapewatch
from scrapewatch.integrations import httpx as sw_httpx

with scrapewatch.watch("books", rules="rules.yml") as w:
    with httpx.Client(event_hooks=sw_httpx.hooks(w, proxy="datacenter")) as client:
        for page in range(1, 51):
            r = client.get(f"https://books.toscrape.com/catalogue/page-{page}.html")
            for item in parse(r.text):
                w.record_record(item)
print(w.verdict.status, w.report_path())
```

On exit `finish()` runs (with `crashed=True` if an exception is propagating; the exception is
re-raised). Monitoring errors never raise; they are counted.

httpx details (fixed in item 16, `integrations/httpx.py`): `hooks(w, proxy=...)` and
`async_hooks(w, proxy=...)` return the `event_hooks` mapping; `hooks()` sets the run's
`integration` to `httpx` unless `watch()` was given another name. The response hook runs
before httpx reads the body, so it wraps that response's `read`/`close` (`aread`/`aclose`)
and records when the body has been read or the response is closed (streaming). A followed
redirect chain is one event: `url` is the first request, `final_url` the last, and the bytes
of every hop in `response.history` are included; a 3xx that is not followed is its own event.
Per-request options go in `extensions={"scrapewatch": {...}}` with the keys `proxy`,
`attempt`, `retry_times`, `request_key` and `resource_type`. Transport errors never reach a
response hook, so the scraper records them in its `except` block:

```python
try:
    r = client.get(url)
except httpx.RequestError as exc:
    sw_httpx.record_error(w, exc)   # request defaults to exc.request; never raises
```

An error while a body is being read is recorded by the hooks (with the status) and a later
`record_error` for the same request is ignored. Interrupts and task cancellation are not
recorded.

Conditional requests and in-run dedupe (item 22, `scrapewatch.waste`):

```python
seen = RunDedupe(w)                                   # skipped URLs → waste.deduped_requests
with ConditionalCache(w.settings.history.path, watch=w) as cache:
    client = httpx.Client(event_hooks=sw_httpx.hooks(w, cache=cache))
    for url in urls:
        if seen.seen_before(url):                     # canonical URL (section 10.5 defaults)
            continue
        r = client.get(url)                           # If-None-Match / If-Modified-Since added
        changed = not sw_httpx.unchanged(r)           # False for a 304 or the same body hash
        for item in (parse(r.text) if changed else items_saved_for(url)):
            w.record_record(item, unchanged=not changed)
```

`hooks(w, cache=...)` and `async_hooks(w, cache=...)` add the cache's validators to GET
requests that do not carry their own, update the cache from every complete GET response
(status 200 or 304; the cache key is the final URL) and set `cache.conditional` and
`cache.unchanged` on the event. Without a cache, a 304 to a request that carried validators
is still `unchanged`. The requests adapter takes the same `cache=` (`adapter`, `mount`) and
has `sw_requests.unchanged(response)`; a streamed body larger than the guard window is never
hashed. The cache fails open (lookups return no validators, updates report "changed") and
counts its failures in the Watch given to it.

### 3.2 check()

```python
def check(path, *, rules, history=None, name=None, fmt=None, published_run=None) -> Run
```

`published_run` (since 0.3.0) is the id of the run the publish gate promoted last, which
`scrapewatch check --promote-to` passes: see `batch.history_elsewhere` in 8.2.

What the CLI runs: read CSV/JSONL/Parquet, clean and check every row, compare with history,
return the Run with its verdict.

Details fixed while building (item 12): rows are streamed (`check_records(...,
keep_records=False)`), so memory does not grow with the file beyond the per-run statistics.
`history=None` means `history.path` from the environment or `.scrapewatch`; the run is stored
there (field stats, value hashes, findings, summary) like a `watch()` run. A history that
cannot be opened or read holds the run (fail closed) instead of raising. The name defaults
to the rules' `name`, else the file stem. Readers (`io/readers.py`): CSV via `csv.DictReader`
with an empty cell read as `None`; JSONL one object per line (a `.json` file holding one
array also works); Parquet through pyarrow in batches; `.gz` files are decompressed. Bad
rules raise `RulesError`, an unreadable file `ReadError` (both exit 3 in the CLI).

### 3.3 PublishGate

```python
gate = scrapewatch.PublishGate("data/books.jsonl", keep_good=3, promote_on_warn=True)
with scrapewatch.watch("books", rules="rules.yml") as w:
    with gate.stage(w.run.run_id) as staging:
        with open(staging, "w") as fh:
            for item in scrape():
                rec = w.record_record(item)
                fh.write(json.dumps(rec.data if rec else item) + "\n")
if gate.promote(w.run.run_id, w.verdict):
    print("live output updated")
else:
    print("held; last good output still live:", gate.last_good())
```

### 3.4 classify()

```python
result = scrapewatch.classify(status=403, headers=resp.headers, body=resp.content, url=url)
result.label      # GuardLabel.CHALLENGE
result.vendor     # "cloudflare"
```

### 3.5 Integrations (one short snippet each)

requests:

```python
import requests
from scrapewatch.integrations import requests as sw_requests
session = requests.Session()
sw_requests.mount(session, w, proxy="residential-a")   # or session.mount(prefix, sw_requests.adapter(w, ...))
```

The adapter reads the body inside `send` for non-streamed requests (requests reads it right
after anyway) and records connection errors before re-raising them. With `stream=True` it
records when `iter_content` is exhausted or the response is closed; the guard sees the body
only if it fit in `guard.body_window_bytes`, otherwise it judges status and headers only
(`body_seen`, section 6.1).

Playwright (sync):

```python
from scrapewatch.integrations import playwright as sw_pw
from scrapewatch.waste import install_route_blocker
context = browser.new_context()
sw_pw.attach(context, w, proxy="browser-pool")
install_route_blocker(context, w)          # opt-in waste cutter
```

Fixed in item 18: the listeners are `requestfinished` (not `response`, so `request.sizes()`
is final), `requestfailed` (an `error` event with Playwright's failure text, type
`RequestFailedError`) and `close` (browser time from `attach` to the close of the context or
page, through `Watch.add_browser_seconds`). Each redirect hop is an event; the response after
a redirect carries the chain's first URL as `url` and its own as `final_url`. The guard reads
the body and `all_headers()` (cookie names included) of documents only; sub-resources are
judged by status and headers (`body_seen`, section 6.1). `xhr` and `fetch` map to `xhr`.
A document loaded in an iframe (ad, consent, payment and login frames) maps to `other` (item
24): it is not the page the scraper reads, so it is judged by status and headers only and is
not counted in `document_responses` or `bad_documents`.

Fixed in item 21 (`waste/routes.py`): `install_route_blocker(context_or_page, w, policy)`
(and `install_route_blocker_async`) routes `**/*`. A navigation request is never blocked; a URL
matching a `BlockPolicy.allow` pattern is never blocked; otherwise a request is aborted
(`blockedbyclient`) when its resource type is in `resource_types` (default image, media, font;
`document` is rejected), its host or a parent domain is in `waste/trackers.txt` with
`block_trackers`, or its URL matches `block_url_globs`. Patterns are `fnmatch` globs on the
whole URL. A block is not a response event: `Watch.add_blocked` counts it in
`waste.blocked_requests` with the estimate of section 11.3 in `waste.bytes_saved_estimate`,
and `attach()` skips its `requestfailed`. Every other request goes to `route.fallback()`, so
the user's own routes still run. The handler fails open (the request goes through). Routing
turns off Playwright's HTTP cache for that context. For HTTP clients,
`scrapewatch.waste.compression_headers()` returns `Accept-Encoding: gzip, deflate, br`, with
`br` only when `brotli` or `brotlicffi` is installed (otherwise the client could not decode it).

Scrapy (settings.py):

```python
EXTENSIONS = {"scrapewatch.integrations.scrapy.ScrapewatchExtension": 0}
DOWNLOADER_MIDDLEWARES = {"scrapewatch.integrations.scrapy.ScrapewatchDownloaderMiddleware": 900}
ITEM_PIPELINES = {"scrapewatch.integrations.scrapy.ScrapewatchPipeline": 1000}
SCRAPEWATCH_RULES = "rules.yml"
SCRAPEWATCH_CONFIG = "scrapewatch.yml"      # optional
SCRAPEWATCH_PROXY_META_KEY = "proxy_label"  # request.meta key holding the proxy label
```

Fixed in item 19: more settings are `SCRAPEWATCH_ENABLED` (default True), `SCRAPEWATCH_NAME`
(default: the spider's name), `SCRAPEWATCH_PROXY` (label when the meta key is absent) and
`SCRAPEWATCH_DROP_UNUSABLE` (default False). The extension keeps the Watch on
`crawler.scrapewatch`, finishes it on `spider_closed` (`crashed` for the reasons `shutdown`
and `cancelled`) and sets `scrapewatch/*` stats (verdict, run id, counts, labels, cost, report
path); it never closes the spider. The middleware gives each request a key in
`request.meta["scrapewatch_request_key"]` that its retries share, so a retry is linked to its
first attempt; a redirect hop gets a new key, and the response after a redirect carries
`meta["redirect_urls"][0]` as `url`. `IgnoreRequest` (robots.txt, offsite) is not a failure
and is not recorded. The pipeline writes fixes back to the item (fields a `scrapy.Item` does
not declare are left out) and never puts findings in items. Middleware methods take
`spider=None`, as Scrapy 2.13+ expects.

Crawlee for Python:

```python
from scrapewatch.integrations import crawlee as sw_crawlee
crawler = BeautifulSoupCrawler(http_client=sw_crawlee.http_client(w, proxy="datacenter"))
sw_crawlee.attach(crawler, w)        # checks the wiring (raises TypeError if it cannot measure)

crawler = PlaywrightCrawler()
sw_crawlee.attach(crawler, w, proxy="browser-pool")   # Playwright listeners on every page
```

HTTP crawlers need `http_client(w)`: Crawlee's `HttpxHttpClient` carrying the httpx hooks
(any `event_hooks` you pass are kept, yours first). The `crawlee` extra is
`crawlee[beautifulsoup,httpx]`; the Playwright crawler also needs `crawlee[playwright]`
dependencies (the `playwright` extra plus what `crawlee[httpx]` already brings). Decision:
D20.

Any language (CLI):

```bash
scrapewatch check output.jsonl --rules rules.yml --report report.html --promote-to data/live.jsonl
echo $?   # 0 pass, 1 warn, 2 hold, 3 error
```

---

## 4. Package layout, import rules, dependencies

```
src/scrapewatch/
  __init__.py        public API re-exports
  _version.py        __version__
  errors.py          exception hierarchy
  models.py          data model (L0)
  config.py          Settings, CostConfig, ... (L0)
  _yaml.py           safe YAML loader with YAML 1.2 booleans (L0)
  redact.py          header/url/cookie redaction (L0)
  history/           store.py (SQLite), baselines.py, migrations.py (L1)
  cost/              meter.py (L1)
  guard/             features.py, rules.py, classify.py, rules/guard-rules.yml (L1)
  clean/             pipeline.py, price.py, number.py, date.py, text.py, url.py, dedupe.py (L1)
  checks/            rules.py, expr.py, engine.py, verdict.py (L1; engine uses history.baselines)
  io/                readers.py (L1)
  gate.py            publish gate (L2)
  report/            html.py, summary.py (L2)
  alerts/            base.py, telegram.py, slack.py, email.py, webhook.py (L2)
  runtime.py         Watch, watch() — wires L0..L2 together (L3)
  integrations/      httpx.py, requests.py, playwright.py, scrapy/, crawlee.py (L4)
  waste/             routes.py, cache.py, dedupe.py (L4)
  cli/               main.py (L4)
```

Import rules (enforced by `tests/test_layering.py`, build item 1):

- A module may import from its own layer or lower, never higher. L0 imports only the standard
  library, pydantic and PyYAML (config loading through `_yaml.py`, which resolves only
  `true`/`false` as booleans so the `alerts.on` key is not read as YAML 1.1 `True`).
- `runtime.py` is the only module that imports history, cost, guard, clean, checks, report
  and alerts together.
- `integrations/*`, `waste/*` and `cli/*` import third-party frameworks lazily (inside
  functions or behind `try/except ImportError`) so `import scrapewatch.integrations.playwright`
  works without Playwright installed and gives a clear `ImportError` only when used.
- Nothing outside `alerts/` performs network I/O; alerts use `urllib.request` and `smtplib`.

Dependencies: core = pydantic, PyYAML, jsonschema, click (D7). Extras: `httpx`, `requests`,
`playwright`, `scrapy`, `crawlee`, `parquet` (pyarrow), `all`.

---

## 5. Configuration

`scrapewatch.yml` (optional; defaults work with no file):

```yaml
name: books                       # run name; baselines are per name
rules: rules.yml                  # data rules file
history:
  path: .scrapewatch              # directory; history.sqlite lives inside
  backend: sqlite                 # sqlite | jsonl (jsonl: build item 2b, after v0.1)
  keep_runs: 50
  keep_event_days: 30
  baseline_runs: 7
cost:
  currency: USD
  default_proxy: direct
  proxies:
    direct: {per_gb: 0}
    datacenter: {per_gb: 0.8}
    residential-a: {per_gb: 8.0}
  apis:
    unblocker-x: {per_1000_requests: 2.5}
  browser:
    per_minute: 0.0
guard:
  enabled: true
  rules_path: null                # null = bundled guard-rules.yml
  extra_rules: [my-rules.yml]     # merged on top; same ids override
  body_window_bytes: 65536
alerts:
  on: [hold]                      # any of pass, warn, hold
  channels: [telegram, slack]     # empty = every channel whose env vars are set
report_dir: null                  # null = <history.path>/reports
store_events: true                # false = store run summaries and field stats only
```

Resolution order: explicit arguments > environment (`SCRAPEWATCH_HISTORY__PATH`,
`SCRAPEWATCH_NAME`, double underscore for nesting) > file > defaults. `config_hash` on the Run
is the first 6 hex chars of sha256 of the canonical JSON of the resolved settings minus paths,
so runs with different thresholds are visibly different in history.

---

## 6. Response guard and the guard rules YAML

### 6.1 What the guard sees: Features

`guard/features.py::extract_features` turns a raw response into a `Features` object. This is
the only view of a response the rules get, and it is also the fixture format.

| Feature | Source | Notes |
|---|---|---|
| `status` | response | null for transport errors |
| `headers` | redacted allow-list (section 16), lower-case names | |
| `cookie_names` | Set-Cookie names | values never kept |
| `request_url`, `final_url` | client | redirect detection |
| `content_type` | header, lower-case, parameters stripped | |
| `title` | first `<title>` in the body window, whitespace collapsed, max 200 chars | |
| `body_bytes` | decoded length | |
| `text_length` | visible text chars in the window (tags, comments, `script`, `style`, `template` and `title` elements removed, whitespace collapsed) | |
| `text_density` | `text_length / min(body_bytes, window)` | 0.0 to 1.0 |
| `markers` | lower-case marker strings from the rules file found in the window | only markers that matched |
| `has_form_password` | `<input type="password"` in window | login walls |
| `has_captcha_widget` | known widget markers (`g-recaptcha`, `h-captcha`, `cf-turnstile`) | |
| `captcha_guards_form` | every widget sits in a `<form>` that has a field to fill in (text, e-mail, password, textarea, select) | the captcha guards a contact, newsletter or sign-in form; the page is no gate |
| `heading` | text of the first `<h1>` in the window, max 200 chars | with `title`, what the page calls itself (`headline` signal) |
| `main_text_length` | visible text of the page's own: `text_length` without links, `nav`, `header`, `footer`, `aside`, `select` and `button` elements, and without `div`, `section`, `aside`, `dialog` and `form` elements whose id or class names cookies, consent, a header, footer, menu or sidebar | null in a fixture that does not give it: rules then use `text_length`. Measured when a rule asks (`measure_own_text`) |
| `consent_only` | an element whose id or class names cookies or consent holds 40 characters or more, and the rest of the page, outside header, menus and footer, holds under 20 (links counted) | a consent wall in any language |
| `json_error` | the body is a JSON document that reports an error: the words of its top-level `error`, `errors`, `fault`, `exception`, `message`, `code` and `status`, lower-case, max 200 chars | null when it reports none. `errors` beside `data` that holds something is not an error (a partial GraphQL answer) |
| `json_empty` | the body is a JSON object whose row list (`data`, `items`, `results`, `products` and the like) is empty and whose count (`total`, `count` and the like) is 0 | a bare `[]` or `{}` and an empty list without a count are not judged |
| `cut_off` | the body stops before its end: over 1,024 bytes short of its `Content-Length` (not compressed), HTML that ends inside a tag or script, or with a `div`, list, table, `main`, `section` or `article` open and neither `</body>` nor `</html>`, or JSON without its closing bracket | 204, 304, empty and partial (206) answers are not judged |
| `empty_body` | a body was handed over and holds no byte (in memory only) | `generic.empty.no_body`; in a run, for pages fetched with GET only |
| `sniffed_html` | the body opens like an HTML document (`<!doctype html`, `<html`, `<head>`, `<body`) though its content type is not an HTML one, or is missing (in memory only) | the body is then read as a page, and `content_type: text/html` signals match |
| `redirect_target` | where the `Location` of a 3xx that nobody followed points (in memory only) | `final_url_regex` and `locale_changed` judge it as they judge a final URL |
| `baseline_p50_bytes` | history size baseline for domain + path pattern | empty shell |
| `body_window` | first `body_window_bytes` decoded, in memory only | never stored |
| `decode_error` | the window could not be decoded (declared charset, UTF-8 and cp1252 all failed, or NUL bytes) | label `unknown` when no rule matches; `ok` with the signal "binary body under its own content type: not read" when the content type says the body is no text (an image, a PDF, an archive: anything but `text/*`, JSON, XML, HTML, a script, YAML, CSV or a form). Since 2026.12.5 such a window is read as Latin-1 unless it holds NUL bytes or its content type is not text, so markup, markers and text length are still judged |
| `transport_error` | no response (timeout, DNS, TLS, reset) | label `error` when no rule matches |
| `body_seen` | false when the integration never read the body (`meta={"body_seen": False}`, a streamed response closed unread) | body signals (`body_marker`, `body_regex`, `title_regex`, `size_below*`, `text_*`, `has_*`) then never match; default true |
| `window_truncated` | true when the body is longer than the window (in memory only, like `body_seen`) | `text_length_below` and `text_density_below` then never match: the text counted is only part of the page (item 24) |

The window is the first 64 KiB by default. When that window was cut from a longer body and
holds under 200 characters of visible text (a page that opens with more script and style than
the window holds), the guard reads a window four times as long instead, once. The same longer
look follows when a cut window is called `ok` while a rule matched in everything but the
amount of text: every "little text" signal is unknown on a cut window, so a block page was
`block` with 60 KiB of script behind it and `ok` with 70 KiB. A page no rule waits for is
read once. Both `classify()` and the runtime go through `classify.classify_body`, which
does this. On such a long
page a `main_regex` of the shape "tag end, spaces, words" (twelve of the fifteen bundled
ones) is not tried at every tag end: its words are tried where text follows a tag end, the
only places it can match (`GuardRuleSet.after_tag`, `features.text_starts`). The answer is
the same, and 256 KiB of tags with nothing between them cost 0.14 s where they cost
0.29 s. Visible text
excludes comments, scripts, styles, templates and the title, including one the window cut
before its closing tag. Non-HTML content types (JSON, images) skip text analysis; the guard
still applies status and header rules, and a body that starts with `{` or `[` is parsed as
JSON (up to 4 MiB) for `json_error` and `json_empty`, whatever its content type says. `extract_features(..., markers=...)` takes the rule set's
`body_marker` strings (default: the bundled rules). A fixture may carry a `body_window` of at
most 200 hand-written characters so `body_regex` rules can be tested; it never holds a page.

Regex boundedness (loader): a rule regex must compile, be at most 300 characters, and contain
no quantified group that itself contains a quantifier (`(.*)+`, `(a+)*`) and no adjacent
unbounded wildcards (`.*.*`).

### 6.2 Rules file format

`src/scrapewatch/guard/rules/guard-rules.yml`:

```yaml
schema_version: 1          # format of this file
rules_version: "2026.11.0" # calendar version of the rule set; bump on any rule change
rules:
  - id: cloudflare.challenge          # <vendor or generic>.<label>[.<variant>]
    vendor: cloudflare
    label: challenge
    confidence: 0.95
    since: "2026.11.0"
    notes: "Managed challenge interstitial."
    any:                              # rule matches when ANY group matches
      - all:                          # a group matches when ALL its signals match
          - status: [403, 503]
          - header: {name: server, regex: "^cloudflare$"}
          - body_marker: "cf-chl"
      - all:
          - header: {name: cf-mitigated, regex: "^challenge$"}
  - id: generic.rate_limit.429
    label: rate_limit
    confidence: 0.9
    any:
      - all:
          - status: [429]
```

Signals (exactly one key per signal):

| Signal | Matches when |
|---|---|
| `status: [..]` | status in list |
| `status_between: [low, high]` | low <= status <= high (a status class: `[200, 299]`, `[500, 599]`) |
| `status_not: [..]` | there is a status and it is not in the list (`[404, 410]`: any answer but an honest not-found) |
| `header: {name, regex}` | header present and regex (search, case-insensitive) matches value |
| `header: {name, exists: "true"}` | header present |
| `cookie: regex` | any cookie name matches |
| `body_marker: str` | lower-cased substring found in the window |
| `body_regex: str` | regex (search) on the window; compiled once at load, must be bounded |
| `main_regex: str` | the same on the page's own markup (what `main_text_length` counts); on the window in a fixture |
| `headline: [phrases]` | (a leading "please" is ignored, and a title that looks mis-decoded is also read in thirteen legacy encodings) the title or the first `<h1>`, or a part of either set off by ` - `, ` \| `, `: `, ` · `, ` » ` and the like, is one of the phrases (case, spaces and edge punctuation ignored; a phrase that ends in `*` matches as a prefix; at most 80 characters each) |
| `main_text_below: n` | `main_text_length` < n; never on a window that was cut or could not be decoded |
| `captcha_guards_form: bool`, `consent_only: bool`, `json_empty: bool`, `cut_off: bool`, `empty_body: bool` | feature equals |
| `json_error_regex: str` | the body reports a JSON error and the regex matches its words |
| `locale_changed: true` | the request named a country, language or currency (first path segment such as `/en-us/`, first host label such as `de.`, or a query value of `country`, `region`, `locale`, `lang`, `language`, `currency`, `curr`, `market`, `store`) and the final URL names another in the same place |
| `title_regex: str` | regex on the title |
| `final_url_regex: str` | regex on the final URL (and `final_url != request_url`), or on the `Location` of a 3xx that nobody followed |
| `content_type: str` | prefix match; `text/html` also matches a body that opens like an HTML document under another type |
| `size_below: n` | body_bytes < n |
| `size_below_baseline_pct: p` | baseline exists and body_bytes < p% of baseline p50 |
| `text_density_below: f` | text_density < f |
| `text_length_below: n` | text_length < n |
| `has_form_password: bool`, `has_captcha_widget: bool` | feature equals |

Rule ids: `^[a-z0-9_]+(\.[a-z0-9_]+)+$`, unique in a file. Vendors in v0.1: cloudflare, akamai,
datadome, human (PerimeterX), imperva, kasada, aws_waf, hcaptcha, recaptcha, turnstile, plus
`generic.*` rules (empty shell, consent wall, login wall, rate limit, error page with 200,
redirect to login/geo/currency, soft 404). Rules name vendors by their public product
signatures (header names, cookie names, widget class names). They never describe how to pass
a challenge, and the project does not accept rules that do.

### 6.3 Evaluation

1. Extract features once per response.
2. Evaluate every rule; collect matches with (label, confidence, rule id, matched signals).
3. If no rule matched: label `ok` (or `error` for transport errors, `unknown` when the body
   could not be decoded and its content type does not say it is binary) with confidence 0.
4. Otherwise pick by label precedence captcha > challenge > block > rate_limit > login >
   consent > redirect > error_page > empty > error > unknown > ok, then by higher
   confidence, then by rule order in the file.
5. `GuardResult.signals` lists the matched signal descriptions, e.g.
   `["status in [403]", "header server ~ ^cloudflare$", "marker cf-chl"]`, so the report can
   explain the label.

Redirect classification: a `redirect` label is produced only by rules with
`final_url_regex` (login, geo, currency, consent paths, and since 2026.12.5 the site's front
page in answer to a deeper URL) or `locale_changed`, when the final URL differs from the
request URL. Plain in-site redirects (http to https, trailing slash) stay `ok`, and so does a
site that adds a country to a URL that named none.

A refusal is a refusal whatever status carries it (since 2026.12.5): rules that read the
page's content apply to every status except an honest 404 or 410 (`status_not: [404, 410]`),
and status rules name classes (`status_between`), not lists. "Little text of its own"
(`main_text_below`) is what lets a rule see a notice inside a site's own frame: a shop's menu
and footer can be thousands of characters long around one line that says "Access denied".
The rules that judge by it need a second piece of evidence, mostly the page's own word for
itself (`headline`), and the label `ok` for a page that only talks about a refusal rests on
the text it holds beside the words.

"Little text" is evidence only when the guard saw the whole body as text (a window that
could not be read at all, one with NUL bytes, has no measured text, so `text_length_below`
and `text_density_below` never match it): every rule that uses
`text_length_below` or `text_density_below` describes a small interstitial (challenge, captcha,
rate limit, login, consent, empty, error page), and a page with more than 64 KiB of inline
script and style in `<head>` shows almost no text in its window. The item 24 benchmark found
exactly that on a shop home page that loads hCaptcha's config (labelled captcha before the
fix; fixture `tests/guard/fixtures/hcaptcha.large_page_ok.yml`).

Empty shell: `generic.empty.small_vs_baseline` fires when body is below 30% of the domain's
size baseline, text density is below 0.05 and no captcha widget was found. Without a
baseline, `generic.empty.tiny` fires for HTML documents under 2,048 bytes with text length
under 200, and `generic.empty.app_shell` for a 200 HTML page read whole with under 20
characters of visible text (an app shell that only scripts fill in).

### 6.4 Per-rule tests and contributing a rule

Fixtures: `tests/guard/fixtures/<rule id>[.<variant>].yml`:

```yaml
rule: cloudflare.challenge
expect: {label: challenge, vendor: cloudflare}
features:
  status: 503
  headers: {server: cloudflare, cf-mitigated: challenge, content-type: text/html}
  cookie_names: [__cf_bm]
  title: "Just a moment..."
  body_bytes: 7421
  text_length: 220
  text_density: 0.03
  markers: ["cf-chl"]
```

Negative fixtures: `tests/guard/fixtures/ok.<site>.yml` with `expect: {label: ok}` for real
practice-site features (books.toscrape.com, quotes.toscrape.com, scrapethissite.com) so new
rules do not produce false positives.

`tests/guard/test_rules.py` parametrises over every fixture and asserts the expected label,
vendor and (when given) rule id. A second test fails when any rule id in the rules file has no
fixture. A third test checks every regex compiles and is bounded (no nested quantifiers on
`.*`), and that no fixture contains a marker longer than 200 characters or a key named `body`.

To add a rule:

1. `scrapewatch guard features saved-response.html --status 403` prints the fixture-safe
   features of a response you saved; copy what the rule needs.
2. Add the rule to `guard-rules.yml`, bump `rules_version`, add the fixture.
3. `scrapewatch rules test` (or `pytest tests/guard`).
4. In the pull request say which product the signals come from and that no page body is
   included. Rules that describe how to avoid detection are declined (D2).

---

## 7. Data rules YAML

`rules.yml`, loaded by `checks/rules.py::load_data_rules`:

```yaml
schema_version: 1
name: books                       # run name for baselines (CLI --name overrides)
key: [url]                        # fields forming the dedupe key
schema: schema.json               # optional JSON Schema (draft 2020-12), path relative to this file
fields:
  title:
    type: string
    required: true
    min_length: 1
    clean: [whitespace, html_entities, mojibake]
  price:
    type: number
    required: true
    min: 0
    max: 100000
    clean: [price]
    clean_options: {locale: auto}       # auto | us | eu
    severity: hold                      # severity of this field's findings (default warn)
    coverage_hold_below_pct: 95         # batch: hold if fewer than 95% of records have it
  currency:
    type: string
    allowed: [GBP, USD, EUR]
  sale_price:
    type: number
    min: 0
    clean: [price]
  url:
    type: url
    required: true
    clean: [url]
    clean_options: {drop_params: [utm_*, gclid, fbclid, ref]}
  published_at:
    type: datetime
    clean: [date]
    clean_options: {day_first: false, assume_tz: UTC}
  scraped_at:
    type: date
    max_days_ahead: 1                   # date and datetime fields: a later day is a finding
    max_age_days: 2                     # and so is an older one (both optional)
cross:
  - id: sale_le_regular
    expr: "sale_price <= price"
    when: "sale_price is not None"
    severity: warn
    message: "sale price above regular price"
batch:
  row_count: {warn_pct: 20, hold_pct: 50, hold_above_pct: 900, min_rows: 10}
  coverage: {warn_drop_points: 5, hold_drop_points: 20}
  distribution: {psi_warn: 0.25, new_values_warn_pct: 10}
  changed_share: {warn_above_pct: 50, ignore: [scraped_at], new_keys_warn_pct: 90}
  unit_error:
    fields: [price]                     # not given: fields cleaned with price, and number fields named for money
    ratios: [100, 1000]
    tolerance_pct: 15
    severity: hold
    shift_factor: 5                     # median moved 5x or more either way; null: off
    outlier_factor: 10                  # values 10x outside the baseline's 5th to 95th percentile
    outlier_warn_pct: 1
    outlier_hold_pct: 5
  constant: {min_distinct: 5, min_records: 5, severity: hold}
  currency: {field: currency, value_field: price, expected: [GBP], hold_mismatch_pct: 1}
  duplicates_warn_pct: 1
  encoding_warn_pct: 1
  markup_warn_pct: 1                    # a web page where a value belongs; null: off
  old_copy_min_pct: 2                   # batch.old_copy: least share that differs from the last run; null: off
verdict:
  blocked_share_warn_pct: 2
  blocked_share_hold_pct: 20
  schema_invalid_warn_pct: 1
  schema_invalid_hold_pct: 5
  flagged_warn_pct: 5
  rule_break_hold_pct: 20               # records that break a rule; null: never hold on it
  monitor_errors_warn: 1
  min_usable_records: 1
```

`keep_values: 3` (top level, default 3) sets how many observed values per finding the report
keeps (section 16); `keep_values: 0` keeps none. Rules: `schema` and `fields` may be combined (schema first, then field rules). Field `type`
values: string, number, integer, boolean, date, datetime, url, object, array. A Pydantic model
can be passed programmatically instead of a schema path (`DataRules.json_schema` accepts a
dict; `watch(rules=...)` accepts a `DataRules` object; a helper `DataRules.from_model(Model)`
builds the JSON Schema from a Pydantic model). Unknown keys are errors (pydantic
`extra="forbid"`), so typos fail at load time. `schema_version` bumps on breaking format
changes with a loader shim.

Cross-rule expressions (D16): comparisons (`< <= == != >= >`), `and`, `or`, `not`,
`+ - * /`, `is None`, `is not None`, field names, string/number/bool constants, and calls to
`len`, `abs`, `min`, `max`, `round`. Anything else is a `RulesError` at load time.

---

## 8. Checks engine and verdict logic

### 8.1 Per record (in `check_record`)

1. Cleaning: for each field with a `clean:` list, run the normalizers in order (section 10).
   A flag stops the chain for that field and adds a Finding `clean.<normalizer>.<flag>`.
2. Schema: validate `data` against the JSON Schema (if any). Each error becomes a Finding
   `schema.invalid` (severity info) with the JSON pointer in `field`; the record is unusable.
   The run-level schema-invalid share (8.3) decides warn or hold, so one bad record does not
   hold a run by itself.
3. Field rules: `field.required`, `field.type`, `field.range`, `field.length`, `field.regex`,
   `field.allowed`, `field.date`, each with the field's severity. A record without a required
   field is unusable whatever that severity (since 0.2.0), and so is a record whose required
   field holds a value that is not of its type, such as "N/A" for a price (since 0.3.0): a
   file in which no record has its required fields has no usable records and is held by
   `min_usable_records`. `field.date` compares a `date` or `datetime` value with the day of
   the check (UTC): more than `max_days_ahead` days after it, or more than `max_age_days`
   before it. Without those keys no date is judged; many feeds hold dates in the future.
4. Cross rules: `cross.<id>` with the rule's severity. A rule that cannot be evaluated on a
   record (comparing None with a number, dividing by zero) gives `cross.<id>` with severity
   info and the error in the message; use `when:` to skip records the rule does not apply to.
5. Dedupe key: sha256 of the JSON of the `key` fields (after cleaning). Later duplicates get
   `dup.repeat` (info) and `usable=false`. A record missing a key field gets `dup.key_missing` (warn). Duplicate
   detection needs one `RecordChecker` per run (the runtime and `check_records` keep one);
   `check_record` on its own checks a single record. Rules without a `key` compare whole
   rows (since 0.3.0): a row that repeats an earlier one name for name and value for value
   is a duplicate.

### 8.2 Per batch (in `check_batch`, at finish)

Compared with the baseline (section 12.3) when it exists; otherwise info findings only.

| Check id | Compares | Warn | Hold |
|---|---|---|---|
| `batch.row_count` | records vs baseline median | outside ±20% | below −50%, above +900% (`hold_above_pct`, `null` for never), or below `min_rows` |
| `batch.coverage` | per-field non-null share vs baseline, in points | drop > 5 | drop > 20, or below `coverage_hold_below_pct` |
| `batch.null_rate` | alias view of coverage for the report | | |
| `batch.distribution.numeric` | PSI of a numeric field vs baseline (10 quantile bins) | PSI > 0.25 | PSI > `psi_hold` if set |
| `batch.distribution.categorical` | share of values never seen in baseline | > 10% | |
| `batch.changed_share` | share of same-key records whose value hash changed vs previous run (records marked `unchanged` left out) | > 50% (or < `warn_below_pct`) | > `hold_above_pct` if set |
| `batch.unit_error` | median of field vs baseline median: ratio within 15% of 100, 1000, 1/100, 1/1000, or at least `shift_factor` (5) away either way whatever the number (times 10, another currency). Else single values: the share above `outlier_factor` (10) times the baseline's 95th percentile or below its 5th divided by that. Fields: `unit_error.fields`, or, when that is not given, every field cleaned with `price` and every number field whose name holds `price`, `cost`, `amount`, `fee`, `fare`, `salary`, `msrp` or `rrp` as a word (`fields: []` turns it off) | far values > 1% (`outlier_warn_pct`) | the median (default severity), or far values > 5% (`outlier_hold_pct`); with a `key` in the rules, far values that records new in this run can account for do not count for the hold (a new line of products) |
| `batch.constant` | a field with one value in every record that had at least `min_distinct` (5) different values in the baseline | | hold (default severity) |
| `batch.numeric_share` | share of a field's values that are numbers, for a field that was a number in at least 95% of the baseline's values; in points | drop > 5 | drop > 20 |
| `batch.encoding` | share of a text field's values that hold U+FFFD or UTF-8 bytes spelled in cp1252 ("LumiÃ¨re") | > 1% (`encoding_warn_pct`) | |
| `batch.currency` | share of records where `currency` disagrees with the currency parsed from `value_field` or is outside `expected` | | > 1% |
| `batch.duplicates` | duplicates share | > 1% | > `duplicates_hold_pct` if set |
| `batch.new_keys` | share of this run's keys the previous run did not have, for a feed whose key fields were not new on every baseline run; both runs must hold 20 keys. Rules without a `key`: a row is its own key (known when every field is the same), and the check runs when the previous run shared half of its rows or more with the run before it | > 90% (`changed_share.new_keys_warn_pct`) | > `new_keys_hold_pct` if set |
| `batch.markup` | share of records whose value in a text field starts like an HTML document (`<!doctype html`, `<html`, `<head`, `<title`, `<body`); a field named for the page it keeps (`html`, `..._html`, `markup`, `raw`, `page_source`) is left out | > 1% (`markup_warn_pct`, `null` for never) | |
| `batch.old_copy` | every record equals, key and values, an earlier baseline run that is not the previous one, while the previous one differs in more than 2% of the records (`old_copy_min_pct`, `null` for never; `check()` only: it reads the history) | warn | |
| `batch.field_absent` | a field the rules name (not `required`), a `key` field or a `unit_error` field that no record has | info; `scrapewatch check` prints it as a note | |
| `batch.history_elsewhere` | `check(published_run=...)`: the publish gate promoted a run that this history does not know, whether it holds other runs of the name or none | | hold |

PSI = Σ (actual% − baseline%) × ln(actual% / baseline%) over bins, with 0.5% floors.

Notes: the categorical check runs only for fields whose baseline had at most 20 distinct
values (the stored top values are then complete), so free-text fields such as titles never
trip it. `batch.currency` counts records whose currency is outside `expected` or that carry a
`clean.<normalizer>.extra_conflict` finding (the price string names another currency than the
currency field). `batch.row_count` below `min_rows`, `batch.coverage` below a field's
`coverage_hold_below_pct`, `batch.duplicates`, `batch.encoding`, `batch.markup`,
`batch.field_absent` and `batch.currency` need no history; the rest need a baseline, and without one the run gets a single `batch.baseline`
info finding.

A field whose values are new on every run is not held against its past (since 0.3.0): a text
field more than half of whose most common values, in the median baseline run, appear in no
other baseline run (a scrape date, a run id) gets no categorical check, and a numeric field
whose range lies wholly above the run before in every baseline run (a clock, a counter) gets
no PSI and no unit-error check. Such a field still makes every record count as changed:
`batch.changed_share.ignore` names the fields the value hash leaves out, and the warning
names the fields that look like it. The run after `ignore` changed is not compared (info).
Numbers a file keeps as text ("12.50" in every CSV) are read as numbers for these statistics
when at least nine in ten of a field's values are such text; the record keeps its text.
`BatchStats` accumulates what these checks need record by record, so neither the runtime nor
`check()` keeps a run's records in memory.

### 8.3 Run level (in `compute_verdict`)

| Rule | Warn | Hold |
|---|---|---|
| Blocked share: document responses with a bad label (`counts.bad_documents`) / document responses; in a run without one document, all responses with a bad label / all responses. `unknown` (a body the guard could not read) is a bad label since 0.3.0; an image or a PDF under its own content type is `ok` and not `unknown` | > 2% | > 20% |
| Nothing recorded: no response, no error and no record, in a run without data rules | | hold |
| Schema-invalid records share | > 1% | > 5% |
| Records that break a rule (`counts.rule_breaking_records`: a finding of severity warn or hold; a duplicate is none, and neither is a value a normalizer would not guess at in a record that stays usable) / records | (each one warns, as a finding) | > 20% (`rule_break_hold_pct`, `null` for never) |
| Flagged (unfixable) values: `counts.flags` / records | > 5% | |
| Monitor errors | ≥ 1 | |
| Usable records (only when data rules are set or records were recorded) | | < `min_usable_records` |
| Any finding with severity hold | | hold |
| Any finding with severity warn | warn | |
| Checks engine failed (exception, rules not loadable, history unreadable when the gate is in use) | | hold |
| Run crashed (an exception left the `watch()` block) | | hold |

Verdict = hold if any hold condition, else warn if any warn condition, else pass. Before
`finish` (inside the `with` block) `Watch.verdict` is a hold with the reason "the run has
not finished": until 0.3.0 it was an empty verdict that read as a pass. `reasons`
hold one sentence per triggered condition with the numbers ("blocked share 23.4% is above
20%"). Thresholds come from `verdict:` and `batch:` in rules.yml; the defaults above apply
without a rules file.

### 8.4 Check id vocabulary

`guard.<label>`, `schema.invalid`, `field.required|type|range|length|regex|allowed`,
`cross.<id>`, `dup.repeat`, `dup.key_missing`, `clean.<normalizer>.<flag>` (including
`clean.<normalizer>.error` and the info `clean.<normalizer>.extra_conflict`), `batch.<name>` as
in 8.2 plus `batch.baseline` (info: no baseline yet, or a baseline that holds warn runs), `cost.unknown_label`,
`run.blocked_share|schema_invalid|flagged|monitor_errors|usable_records|checks_failed`.

---

## 9. Publish gate

Goal: the consumer's file is never partially written and never replaced by a failing run.

On-disk layout for output `data/books.jsonl`:

```
data/books.jsonl                         live file (consumer reads this)
data/books.jsonl.scrapewatch/
  staging/<run_id>/books.jsonl           being written
  held/<run_id>/books.jsonl              held runs, kept for inspection (pruned with keep_good)
  good/<run_id>/books.jsonl              copies of the last keep_good promoted outputs
  last-good.json                         pointer: run_id, path, sha256, size, promoted_at, verdict
  journal.json                           present only during a promotion
  lock                                   exclusive lock (O_CREAT|O_EXCL with pid and time)
```

Algorithm:

1. `stage(run_id)` takes the lock (stale after 6 hours or if the pid is dead), runs
   `recover()`, creates `staging/<run_id>/`, yields the path. On exception the file stays in
   staging and the lock is released.
2. `promote(run_id, verdict)`:
   - if verdict is hold, or warn with `promote_on_warn=False`: `hold()`; return False.
   - fsync the staging file; compute sha256 and size.
   - write `journal.json` {run_id, step: "copy"}; copy staging to `good/<run_id>/` (fsync).
   - journal step "replace"; `os.replace(staging, live)` (atomic on the same filesystem; the
     staging dir is beside the live file so this holds); fsync the directory on POSIX.
   - write `last-good.json.tmp`, fsync, `os.replace` to `last-good.json`; delete journal.
   - prune `good/` and `held/` to `keep_good` entries; release the lock; return True.
3. `recover()`: if `journal.json` exists, the previous promotion was interrupted. If the live
   file's hash equals `good/<run_id>` hash, finish the pointer update; otherwise leave live as
   is (it is either the old good file or complete), delete the journal, and record a `run`
   finding `gate.recovered`.
4. `verify_live()` compares the live file hash with the pointer; the CLI prints a warning when
   they differ (someone edited the live file by hand).

Details fixed while building (item 9): the lock taken by `stage()` is held until `promote()`
or `hold()` (or `release()`), and released at once if staging raises. The journal is written
in place with fsync (it carries run id, sha256, size and the verdict, so recovery writes the
right pointer). Rolling back removes the `good/<run_id>` copy and keeps the staging file. A
lock is stale after 6 hours or when its pid is not running on the same host (checked with
`os.kill(pid, 0)` on POSIX and `OpenProcess` on Windows). A promotion without a verdict holds;
a promotion with nothing staged or with an unreadable pointer raises `GateError`. The
actions of the last recovery are on `gate.recovered` for the caller to report as
`gate.recovered` findings.

Crash safety: at every step the live path is either the previous complete file or the new
complete file. Directory outputs (many files per run) use `DirectoryPublishGate` (item 9b):
the same journal, with the swap `rename(live, prev)`, `rename(staging, live)`, pointer,
`rmtree(prev)`, where `prev` is `<output>.scrapewatch/prev/<name>`. The pointer's hash is a
tree hash (sorted relative paths and file hashes). Recovery reads the state on disk: if the
live directory already has the new tree hash the promotion is completed (pointer written,
`prev` removed); otherwise `prev` is renamed back when the live directory is missing, and the
promotion is rolled back. Cross-filesystem outputs raise `GateError` at `stage()` time.

The gate fails closed: a missing verdict, an unreadable pointer, a lock that cannot be taken,
or a checks engine exception all mean "do not promote".

A live path that is a symbolic link stays one (since 0.3.0): the gate guards the file the
link points at and keeps its state beside that file. Before, the link was replaced by a
plain file and the file a web server read through another path never changed.

`scrapewatch check --promote-to LIVE` adds three things around the gate. The file to check
may not be LIVE itself (exit 3): a file written straight to the live path is live before it
is checked. When the gate promoted before and the history does not know that run
(`batch.history_elsewhere`), the run is held: the default history folder is relative to the
working folder, so a job started somewhere else would compare with nothing, or with the runs
of a history that belongs to that other folder, and publish. A live path that is a hard link
to the file a server reads is not seen: the path gets the new file and the other name keeps
the old one. And when the summary cannot be printed (a full disk under a redirected
stdout, a closed pipe), the exit code is still the verdict's, not 3: the file is already
published or held by then.

---

## 10. Cleaning

Every normalizer has the signature `(value, options) -> CleanOutcome` and is registered under
the name used in `clean:` lists. A normalizer returns one of:

- unchanged (`changed=False`): nothing to do;
- fixed (`changed=True`, `value=new`): exactly one defensible reading; a `Fix` is recorded;
- flagged (`flag="<name>"`): more than one reading, or a value that cannot be made safe; the
  value is left as is and a Finding `clean.<normalizer>.<flag>` (severity warn, or the
  field's severity) is recorded. A flag stops the chain for that field.

`None` and empty strings pass through unchanged (required-ness is a field rule, not a
normalizer's job); the pipeline enforces this by not calling normalizers for them. Numbers come back as `float` (or `int` when integral and the field type is
integer); Decimal is used internally so "0.1" + "0.2" artefacts do not appear.

### 10.1 price

Options: `locale: auto|us|eu` (default auto), `currency_default: null`, `allow_free: false`.

| Input | Output | Fix or flag |
|---|---|---|
| `"$1,299.00"` | `1299.0`, extra `{currency: "USD"}` | fix |
| `"1.299,00 €"` | `1299.0`, `{currency: "EUR"}` | fix |
| `"Rs. 499"` | `499.0`, `{currency: "INR"}` | fix |
| `"£51.77"` | `51.77`, `{currency: "GBP"}` | fix |
| `"CHF 12.50"` | `12.5`, `{currency: "CHF"}` | fix |
| `"12,99"` | `12.99` | fix: a single separator followed by exactly two digits is decimal |
| `"1,299"` (locale auto) | unchanged | flag `ambiguous_separator` (1299 or 1.299) |
| `"1,299"` (locale us) | `1299.0` | fix |
| `"1.299"` (locale eu) | `1299.0` | fix |
| `"$10 – $20"` | unchanged | flag `range` |
| `"Free"` | `0.0` only with `allow_free: true` | otherwise flag `non_numeric` |
| `"-5.00"` | unchanged | flag `negative` |
| `"Price on request"` | unchanged | flag `non_numeric` |
| `1299` (already numeric) | unchanged | no fix |
| `"$ 1 299,00"` | `1299.0`, USD | fix (space thousands, comma decimal) |

Currency symbols and codes recognised: `$ (USD unless prefixed A$/C$/NZ$/S$/HK$/MX$/R$),
€, £, ¥ (JPY), ₹/Rs/Rs. (INR), ₩, ₽, ₺, ₫, ₪, zł, kr (flag `ambiguous_currency`: SEK/NOK/DKK),
CHF, and any ISO 4217 code adjacent to the number`. A symbol with several currencies flags
`ambiguous_currency` unless `currency_default` is set.

Details fixed while building (item 10): `currency_default` is also the currency of a value
that names none, settles a shared symbol only when it is one of the candidates (`kr` with
`SEK`), and is the reading of a bare `$` when it is a dollar currency (CAD, AUD, ...;
otherwise `$` stays USD). Two currencies that disagree (`€10 USD`) flag `ambiguous_currency`.
For currencies without a minor unit (JPY, KRW, VND, CLP, ...) a single separator before three
digits groups thousands (`¥1,980`). Further flags: `approximate` (`From £10`, `$10+`, `~€20`),
`suffix` (`$12k`), and `non_numeric` for any other text around the number (`£10 inc. VAT`).
Also accepted: apostrophe thousands (`1'299.50`), Indian grouping (`Rs 1,29,999`), a trailing
`,-` or `.-` for no fraction (`12,- €`, `CHF 12.-`), NBSP and thin spaces. The pipeline passes
the field's `type` to normalizers as the reserved option `_field_type`, so integer fields get
`int` values. Goldens: `tests/fixtures/clean/price.yml` and `number.yml`.

### 10.2 number

Options: `locale`, `allow_suffix: false` (k, M), `integer: false`.

| Input | Output | |
|---|---|---|
| `"1 234,5"` | `1234.5` | fix |
| `"1,234.56"` | `1234.56` | fix |
| `"3.5"` | `3.5` | fix (string to number) |
| `"12k"` | `12000` with `allow_suffix` | else flag `suffix` |
| `"≈ 40"` / `"40+"` | unchanged | flag `approximate` |
| `"n/a"` | unchanged | flag `non_numeric` |
| `"4.5 out of 5"` | unchanged | flag `non_numeric` |

Also: `"10-20"` flags `range`; `"3.5"` with `integer: true` flags `not_integer`; `1.5e3` reads
as 1500; signs `-`, `+` and `−` are kept (negative numbers are fine here, unlike prices);
suffixes are k/K (thousand), M (million), B/bn (billion).

### 10.3 date

Options: `day_first: null|true|false`, `assume_tz: null|"UTC"|IANA name`, `reference_time:
null`, `output: datetime|date`.

| Input | Output | |
|---|---|---|
| `"2026-11-05T14:12:03+01:00"` | `"2026-11-05T13:12:03Z"` | fix (converted to UTC) |
| `"2026-11-05T14:12:03Z"` | unchanged | no fix |
| `"2026-11-05 14:12"` with `assume_tz: Europe/Berlin` | `"2026-11-05T13:12:00Z"` | fix |
| `"2026-11-05 14:12"` without `assume_tz` | unchanged | flag `naive` |
| `"2026-11-05"` | `"2026-11-05"` (date, `output: date`) | fix when input had other formatting, else unchanged |
| `"Nov 5, 2026"` | `"2026-11-05"` | fix (unambiguous month name) |
| `"05/11/2026"` with `day_first: true` | `"2026-11-05"` | fix |
| `"05/11/2026"` without `day_first` | unchanged | flag `ambiguous_order` |
| `"13/11/2026"` | `"2026-11-13"` | fix (13 cannot be a month) |
| `"2 days ago"` with `reference_time` | computed, UTC | fix, plus finding `clean.date.relative` (info) |
| `"2 days ago"` without `reference_time` | unchanged | flag `relative` |
| `"Tue, 05 Nov 2026 14:12:03 GMT"` | `"2026-11-05T14:12:03Z"` | fix (RFC 2822) |
| `"14:12 EST"` style zone abbreviations | unchanged | flag `ambiguous_zone` (abbreviations are not unique) |

Supported inputs: ISO 8601 (with offset, Z, or naive), RFC 2822, `YYYY-MM-DD`, `YYYY/MM/DD`,
`DD.MM.YYYY`, `DD/MM/YYYY` and `MM/DD/YYYY` (with `day_first`), month names in English (full
and three-letter), Unix epoch seconds and milliseconds (10 or 13 digits). Output is ISO 8601
in UTC with a `Z` suffix. No dateutil dependency; the parser is a fixed set of regexes.

Details fixed while building (item 11): `output: null` (the default) keeps dates as dates and
datetimes as datetimes; `output: datetime` turns a date into local midnight in `assume_tz`.
`DD.MM.YYYY` is always day first; `05/05/2026` needs no `day_first`. Further flags:
`no_year` (`November 5`), `two_digit_year` (`05/11/26`), `invalid` (`2026-02-30`, `13:12 PM`),
`unparseable`, and `nonexistent_time` / `ambiguous_time` for local times skipped or repeated by
a DST change in `assume_tz` (`2026-03-29 02:30` and `2026-10-25 02:30` in Europe/Berlin).
Relative dates support seconds to weeks, `today` and `yesterday`; months and years have no
fixed length and stay flagged `relative`. Python `date`/`datetime` values and integer epochs
are accepted as well as strings. Only `Z`, `UTC`, `GMT`, `UT` and numeric offsets count as
zones.

### 10.4 whitespace, html_entities, mojibake, strip_tags (text.py)

| Normalizer | Input | Output | |
|---|---|---|---|
| whitespace | `"  A  Light\n in the Attic "` | `"A Light in the Attic"` | fix: strip, collapse runs, NBSP and zero-width chars to space/removed |
| html_entities | `"Tom &amp; Jerry &#8211; 2"` | `"Tom & Jerry – 2"` | fix (`html.unescape`) |
| strip_tags | `"<b>Bold</b> text"` | `"Bold text"` | fix |
| mojibake | `"CafÃ©"` | `"Café"` | fix when latin-1/cp1252 → utf-8 round-trip succeeds and reduces the count of mojibake markers (`Ã`, `â€`, `Â`) |
| mojibake | `"Ã"` alone | unchanged | flag `undecidable` |
| mojibake | `"naïve"` (valid) | unchanged | no fix |

Details fixed while building (item 11): whitespace removes zero-width space, word joiner, BOM
and soft hyphen but keeps zero-width (non-)joiners, which some scripts and emoji need.
html_entities unescapes until stable (double escaping is undone; more than four levels flag
`undecidable`). strip_tags drops comments and `script`/`style`/`template` content, turns
block tags into a space and never touches `a < b`. mojibake repairs each cp1252-spelled UTF-8
sequence (up to three rounds for double encoding) and only acts when a marker is followed by
a continuation character or the end of the text, so `Âge` is left alone.

### 10.5 url

Options: `base: null`, `drop_params: [utm_*, gclid, fbclid, msclkid, mc_cid, mc_eid, ref,
_ga]`, `keep_fragment: false`, `sort_query: true`, `trailing_slash: keep|add|strip`.

| Input | Output | |
|---|---|---|
| `"HTTPS://Books.ToScrape.com:443/a/../b/?utm_source=x&b=2&a=1"` | `"https://books.toscrape.com/b/?a=1&b=2"` | fix |
| `"/catalogue/x.html"` with `base` | absolute | fix |
| `"/catalogue/x.html"` without `base` | unchanged | flag `relative` |
| `"javascript:void(0)"` / `"mailto:"` | unchanged | flag `not_http` |
| `"https://books.toscrape.com/ü"` | `"https://books.toscrape.com/%C3%BC"` | fix (percent-encoding normalised; a non-ASCII host is IDNA-encoded the same way) |

Details fixed while building (item 11): dot segments are removed as in RFC 3986 5.2.4 (empty
segments such as `a//b` stay), an empty path becomes `/`, a trailing dot on the host goes,
userinfo is kept (redaction is not cleaning's job), drop-param globs match case-insensitively,
sorting is by key and stable for repeated keys, `+` in the query is kept as written, and
`trailing_slash: add` skips paths whose last segment has a dot. Other schemes flag `not_http`;
a bad port or a missing host flags `invalid`.

### 10.6 dedupe (dedupe_key)

Not a field normalizer: `clean/dedupe.py::dedupe_key(record, key_fields)` builds
`sha256:` + hex of the canonical JSON of the key fields after cleaning. Missing key fields
produce a finding `dup.key_missing` (warn) and no key.

### 10.7 Safe fix vs flag

A fix is safe when: the parse has exactly one reading under the given options; it loses no
information the field type keeps (a price string's currency goes to `extra`, which the engine
writes into the `currency` field when that field is empty); and it can be explained in one
sentence in the report. Everything else is a flag. Normalizers never: guess locale from the
first value seen, guess the year, invent a currency, or coerce `None`.

A normalizer may also return a `note` with a fix: an info finding `clean.<name>.<note>` that
explains how the value was read (only `clean.date.relative` so far). Info findings do not
count as flags.

---

## 11. Cost model

### 11.1 Config

`cost:` in scrapewatch.yml (section 5): `proxies.<label>.per_gb`, `apis.<label>.per_1000_requests`,
`browser.per_minute`, `default_proxy`. A proxy label is whatever the integration passed as
`proxy=` (or the Scrapy `request.meta[SCRAPEWATCH_PROXY_META_KEY]`); if the label is in
`apis` it is priced per request instead of per byte. Unknown labels are priced at 0 and
produce one `run` finding `cost.unknown_label` (info) listing them.

### 11.2 Formulas

```
cost(event)            = wire_bytes / 1e9 × per_gb[proxy]            (proxy label)
                       = per_1000_requests[label] / 1000               (api label)
browser_cost(run)      = browser_minutes × per_minute
cost(run)              = Σ cost(event) + browser_cost(run)
cost(domain)           = Σ cost(event) for events of that domain + browser_cost × share of
                         document responses of that domain
cost(proxy)            = Σ cost(event) for events with that label
cost_per_record        = cost(run) / records                 (null when records = 0)
cost_per_usable_record = cost(run) / usable_records          (null when usable_records = 0)
per_1000_records       = cost_per_record × 1000          (set only when cost_per_record < 0.01)
per_1000_usable_records = cost_per_usable_record × 1000  (same rule)

waste:
  retry_cost             = Σ cost(event) with attempt > 1
  failed_cost            = Σ cost(event) with label in BAD_LABELS or status ≥ 400 or error
  unchanged_refetch_cost = Σ cost(event) with cache.unchanged, status ≠ 304 and wire_bytes > 0
  blockable_cost         = Σ cost(event) with resource_type in {image, media, font}
  total_waste_cost       = sum of the four (an event is counted once, in the first matching
                           category in this order: retry, failed, unchanged, blockable)
```

Bytes by resource type and the four waste categories are also reported in bytes and request
counts. Browser time given with a domain (`add_browser_seconds(s, domain=...)`) is charged to that
domain; other browser time is spread by document-response share (by response share when the
run had no documents). A request skipped by the in-run dedupe costs nothing: it is not an
event, only `deduped_requests` (`Watch.add_deduped`; an event an integration marks
`cache.deduped` is counted there too and priced at 0). `conditional_hits` counts 304 answers
to conditional requests; a 304 is the cheap path, so it is never an unchanged refetch (D22).
`blocked_requests` and `bytes_saved_estimate` come from the route blocker. Costs are stored
in the configured currency with full float precision; the report
rounds for display and shows "< $0.0001" rather than 0. When the cost per usable record is
below 0.01 (in the run's currency) the headline figure everywhere (report tiles, history
sparkline, `scrapewatch cost`, alerts) is the cost per 1,000 usable records, e.g. "$0.0115
per 1,000 usable records"; the same holds for the cost per record. `summary.json` carries
both per-1,000 fields (null when the per-record cost is 0.01 or more), and
`CostBreakdown.headline()` returns the figure and unit to show.

### 11.3 How wire bytes are measured in each integration

| Integration | `wire_bytes` | `bytes_source` | Known limits |
|---|---|---|---|
| httpx | `response.num_bytes_downloaded` after the body is read, plus header estimate, summed over the redirect hops | measured (content_length for a response a transport built already read, such as `httpx.Response(content=...)` in a mock transport: no stream count exists, so Content-Length is used) | Hook runs on the response event before the body is read; the integration wraps `response.read()`/`aread()` and `close()`/`aclose()` to get the final count (verified in `tests/integrations/test_httpx.py` with gzip bodies). A streamed response closed early counts the bytes read so far. HTTP/2 framing and TLS bytes are not included. |
| requests | urllib3's `HTTPResponse.tell()` once the body is read (compressed bytes off the socket); for chunked bodies, where `tell()` stays 0, the raw chunk payload urllib3 passes to its decoder; plus header estimate | measured (content_length, then decoded, only when neither count exists) | Verified in `tests/integrations/test_requests.py` against a local gzip server with Content-Length, close-delimited and chunked bodies, on urllib3 2.x and 1.26. Chunk-size lines are not counted. The chunked count wraps urllib3's private `_decode` on each response; if it is missing, the labelled fallbacks apply. Retries inside urllib3 (`max_retries`) are not seen. Each redirect hop is an event; the response after a redirect has the first URL as `url` and its own as `final_url`. |
| Playwright | `request.sizes()` at `requestfinished` → `responseBodySize + responseHeadersSize` (encoded) | measured (verified in `tests/integrations/test_playwright.py`: a gzip image counts its encoded size) | Responses served from the browser cache or a service worker report 0 or cached sizes; events carry `cache.unchanged` when `from_cache`-like signals are available. Aborted routes record 0 bytes and an estimate in `bytes_saved_estimate` (median size of that resource type seen earlier in the run, else a fixed table: image 45 KiB, font 60 KiB, media 500 KiB, script 80 KiB, stylesheet 30 KiB). |
| Scrapy | middleware at priority 900 sees `len(response.body)` before `HttpCompressionMiddleware` (590) decodes it, plus header estimate; 0 for responses flagged `cached` | measured | Verified in `tests/integrations/test_scrapy.py` by a real crawl through the full chain (Scrapy 2.19): the body at 900 equals the gzip bytes the server sent, the spider gets the decoded page. If Scrapy's ordering changes, that test fails; fall back to Content-Length then. The guard gets a window the middleware decodes itself (gzip, deflate, br; at most `guard.body_window_bytes` of output, the full size from the gzip trailer), so a compression bomb costs nothing. |
| Crawlee | HTTP crawlers: as httpx, through `sw_crawlee.http_client(w)`; Playwright crawler: as Playwright, per page | measured | Verified in `tests/integrations/test_crawlee.py` (Crawlee 1.11, gzip pages, BeautifulSoupCrawler and PlaywrightCrawler). An HTTP crawler on Crawlee's default client (impit) cannot be measured, so `attach()` refuses it. |
| CLI (`check`) | none: a file check sees records, not responses, so its run has no cost figures (D23) | n/a | Cost needs the scraper's responses: use `watch()` or an integration. A `--events` file input is a v0.2 candidate, not in 0.1. |

Header estimate = Σ (len(name) + len(value) + 4) + 2 over response headers, which is close
to HTTP/1.1 on the wire and an over-estimate under HTTP/2 (HPACK). The report labels totals
as "measured" only when every event in the run is measured.

---

## 12. History store

### 12.1 Files

`<history.path>/history.sqlite` (WAL mode, `busy_timeout` 5 s; a store dropped without
`close()`, such as a run that was never finished, closes its connection when collected), plus
`<history.path>/reports/<name>/<started_at>_<run_id[:8]>.html` and `.json` (`report_dir`
replaces `<history.path>/reports` when set; `started_at` is written `YYYY-MM-DDTHH-MM-SS` so
the name is valid on Windows). `SCRAPEWATCH_HOME`
or `history.path` relocates everything. The JSONL backend (later item) writes
`runs.jsonl` and `events/<run_id>.jsonl` instead, append-only.

### 12.2 Schema (sqlite, `schema_version` row in `meta`)

```sql
meta(key TEXT PRIMARY KEY, value TEXT);                       -- schema_version, created_at
runs(run_id TEXT PRIMARY KEY, name TEXT, started_at TEXT, finished_at TEXT, status TEXT,
     verdict TEXT, records INTEGER, usable_records INTEGER, cost_total REAL,
     scrapewatch_version TEXT, rules_version TEXT, config_hash TEXT, summary_json TEXT);
events(event_id TEXT PRIMARY KEY, run_id TEXT, ts TEXT, domain TEXT, path_pattern TEXT,
       status INTEGER, label TEXT, resource_type TEXT, proxy TEXT, attempt INTEGER,
       wire_bytes INTEGER, body_bytes INTEGER, cost REAL, unchanged INTEGER, event_json TEXT);
field_stats(run_id TEXT, field TEXT, count INTEGER, null_count INTEGER, distinct_count INTEGER,
            numeric_count INTEGER, p05 REAL, p50 REAL, p95 REAL, mean REAL,
            hist_json TEXT, top_values_json TEXT, PRIMARY KEY (run_id, field));
record_hashes(run_id TEXT, dedupe_key TEXT, value_hash TEXT, PRIMARY KEY (run_id, dedupe_key));
findings(finding_id TEXT PRIMARY KEY, run_id TEXT, scope TEXT, check_id TEXT, severity TEXT,
         field TEXT, message TEXT, finding_json TEXT);
size_baseline(domain TEXT, path_pattern TEXT, n INTEGER, p50_bytes INTEGER, updated_at TEXT,
              PRIMARY KEY (domain, path_pattern));
cache_entries(url TEXT PRIMARY KEY, etag TEXT, last_modified TEXT, body_sha256 TEXT, seen_at TEXT);
-- indexes: events(run_id), events(domain, path_pattern, label), runs(name, started_at), findings(run_id)
```

`cache_entries` belongs to the waste cutter's `ConditionalCache` (item 22): the key is the
canonical URL (section 10.5 defaults) with secret-looking query values redacted, never a body,
only its SHA-256. The cache uses its own connection, reads by primary key and writes in
batches of 200 entries or every 2 seconds, and on `close()`.

`path_pattern` replaces digit runs in the URL path with `{n}` and keeps at most three
segments, so `/catalogue/page-2.html` and `/catalogue/page-3.html` share a size baseline.

`hist_json` holds 10 quantile-bin edges and counts for numeric fields; `top_values_json` the
20 most common values with counts for strings (hashes of them under `keep_values: 0`,
section 16). These are what batch checks read, so the
store never needs the raw records.

### 12.3 Baselines

`compute_baseline(store, name, n=7, min_runs=3)` takes the last `n` runs with status finished
and verdict pass (D6, D15). When fewer than `min_runs` passed, the last `n` runs that ended
in pass or warn stand in, if there are `min_runs` of them, and the run says so in a
`batch.baseline` info finding (since 0.3.0: a feed with a small standing flaw warns on every
run and was never compared with its history at all). A held run is never part of a baseline.
With fewer than `min_runs` either way it returns an empty baseline and batch
checks emit info findings ("no baseline yet, 2 of 3 passing runs"). Row count baseline is the
median; per-field coverage and quantiles are medians across runs; categorical top values are
unioned; `previous_value_hashes` come from the most recent passing run only. The numeric
histogram baseline is the element-wise median of the runs' 10 quantile-bin edges with the
mean share per bin. `HistoryStore.field_stats(run_ids)` returns per-run statistics
(`{field: {run_id: FieldStats}}`); `compute_baseline` does the aggregation.

Size baselines (`size_baseline`) are updated by `update_size_baselines(run_id)` from the run's
OK document responses: per domain and path pattern, the run's median body size is blended
with the stored p50, past measurements weighing at most 50.

### 12.4 Retention and maintenance

`prune(keep_runs=50, keep_event_days=30)` deletes events older than the window, record hashes
and field stats of runs beyond `keep_runs`, and run rows beyond 365 days. Run summaries are
small and kept longest. `scrapewatch history prune` runs it; `finish()` runs it once every 20
runs. `VACUUM` is never automatic.

### 12.5 Parallel workers

Several processes may write one run (Scrapy with multiple spiders, a multiprocessing scraper):
the parent creates the run row; each worker opens its own connection, writes events in
batches of 200 (or every 2 seconds) inside one transaction, and never updates `runs`. The
parent's `finish()` aggregates from the tables. SQLite WAL plus `busy_timeout` handles the
contention; a write that still fails after the timeout is counted as a monitor error and
dropped, never retried in a loop. The `watch()` context in a worker is created with
`Watch.attach(run_id=...)` (item 2) rather than `start()`. Workers contribute events only; records
are recorded in the parent process, because field statistics and value hashes are stored per
run rather than per writer. The parent's `finish()` takes response counters from the events
table when it holds more events than the parent wrote itself.

---

## 13. Report, JSON summary, CLI, alerts

### 13.1 HTML report sections (one static file, inline CSS and SVG, no scripts)

1. Header: run name, verdict badge (green pass, amber warn, red hold), started/finished,
   duration, scrapewatch and rules versions.
2. "What this means": the verdict reasons as sentences, and one line on what happened to the
   output (promoted / held, last good run date) when the gate was used.
3. Responses: counts by label with a bar; by domain; the top 20 blocked or empty URLs (query
   values redacted) with label, vendor and matched signals.
4. Data checks: schema/field/cross findings grouped by check with counts and three values seen
   each; batch comparison table (row count, coverage per field, null rate, distribution
   shift, changed share) with baseline values and the threshold that applied.
5. Cleaning: fixes per normalizer with before/after values; flagged values with the flag
   reason and count.
6. Cost: total, per domain, per proxy, per usable record; waste table (retries, failed,
   unchanged refetches, blockable resources) in bytes, requests and money; bytes before vs
   after the waste cutter when enabled; a note on measurement quality (measured vs estimated).
7. History: inline SVG sparklines over the last 30 runs for records, blocked share, cost per
   usable record, with this run marked.
8. Monitor health: monitor errors, overhead p50/p95 per response, events stored.
9. Footer: how to reproduce (`scrapewatch report <run_id>`), file paths.

Plain language throughout: "blocked" rather than "HTTP 403 with WAF signature", with the
technical detail in a smaller line underneath.

Details fixed while building (item 13): `report/html.py::render_html(run, *, history=(),
bad_events=(), gate=None, files=None)` replaces the stub's `findings`/`records_sample`
arguments: batch and run findings are on the Run, record findings and fixes come from
`Run.evidence`, `bad_events` are the first 20 responses with a bad label (kept in memory by
`Watch`, or read from history), `gate` is one sentence on the output and `files` the paths
shown in the footer. The template is `report/templates/base.html`, filled with
`string.Template` (CSS braces need no escaping); every value goes through `html.escape`, URLs
from the data are text, never links, and tables scroll sideways on a phone. Table cells never
break inside a word (they wrap only at spaces and the usual URL break points); a wide table
scrolls instead. `render_html(..., notice=...)` adds a banner, used by the test helper
`scripts/report_sample.py` (fixture numbers, never committed as a picture). Light and dark
colour schemes follow `prefers-color-scheme`. The output is deterministic for a given input
(golden: `tests/fixtures/report/report_warn.html`). `Watch.finish` writes the report and
summary in a guarded step after the overhead numbers and before the store, so
`report_path` is in the stored summary. The Run gained `counts.by_domain`,
`counts.by_bytes_source`, `counts.events_stored` and `overhead_ms_p95` for the report.
`scrapewatch check --report F` writes `F` and `F` with `.json`.

### 13.2 JSON summary

`summary.json` = `Run.model_dump(mode="json")` (section 2.4). Written beside the HTML report
and returned by `scrapewatch history show`.

### 13.3 CLI

| Command | Purpose | Exit |
|---|---|---|
| `scrapewatch check PATH [--rules rules.yml] [--history DIR] [--name N] [--report F] [--json F] [--promote-to LIVE [--hold-on-warn]] [--format csv|jsonl|parquet]` | check a file; optional publish gate (stage a copy of PATH, promote on the verdict) | 0 pass, 1 warn, 2 hold, 3 error |
| `scrapewatch guard classify FILE [--status N] [--url U] [--final-url U]` | classify a saved response (a body, or a raw HTTP response such as `curl -i` output; of several header blocks the last one counts, a byte order mark before `HTTP/` is skipped) | 0; prints label, vendor, rule, signals, and the status it judged with where that came from (the file, `--status`, or assumed 200) |
| `scrapewatch guard features FILE [--status N] [--url U] [--final-url U]` | print a fixture skeleton with fixture-safe features (YAML) | 0 |
| `scrapewatch rules test [FIXTURES] [--rules FILE]` | run every guard fixture (default `tests/guard/fixtures`) against the bundled rules or FILE; a rule without a fixture fails | 0 ok, 1 failures |
| `scrapewatch rules validate FILE` | validate a guard or data rules file; for data rules also `note:` lines for what is valid and checks nothing (a name under `key`, `unit_error.fields`, `changed_share.ignore` or `currency` that is no field, a row-count limit of 100% or more) | 0 ok, 1 invalid |
| `scrapewatch report RUN_ID [--out F]` | re-render HTML | 0 |
| `scrapewatch history list [--name N] [--limit N]` / `show RUN_ID` / `prune` | inspect history | 0 |
| `scrapewatch cost RUN_ID` | cost and waste breakdown | 0 |
| `scrapewatch alert test [--channel C]` | send a test alert | 0 ok, 1 delivery failed |
| `scrapewatch init [--dir D] [--force]` | write starter rules.yml and scrapewatch.yml (never overwrites without `--force`) | 0 |
| `scrapewatch --version` | | 0 |
| `scrapewatch` (no command), `python -m scrapewatch ...` | print the help; the same command line through `python -m` | 0 |

Exit 3 means the tool itself failed (bad arguments, unreadable file, rules error, no
history, unknown run id); CI should treat it like hold. Commands that take a RUN_ID accept a
unique prefix of at least 4 characters. `rules validate` tells guard rules (a top-level
`rules:` list) from data rules by their shape. Click's own usage errors exit 3 as well, not click's default 2. With
`--promote-to`, actions of a gate recovery are added to the Run as `gate.recovered` (info)
findings, and a live file that no longer matches the last-good pointer prints a warning. `check` prints a one-screen text summary (verdict, reasons, counts, cost)
and the report path.

Added in 0.3.0: without `--rules`, `check` takes the file named under `rules:` in
`scrapewatch.yml` (exit 3 when neither names one). A run that had no baseline prints "Not
compared with earlier runs" and the reason under its verdict. The `findings:` line counts
record findings and the run's own (`verdict.counts`); the `fixes:` line says that the file is
not changed. The console streams are set to print what they cannot encode as escapes
(`errors="backslashreplace"`), so a summary never fails on a cp437, cp1252 or ASCII console,
and `history show` writes ASCII-only JSON when the output is not UTF-8. An exception that no
command handles prints its traceback and one `error:` line and exits 3: Python's own exit
code 1 would read as "warn". `check` sends no alert; alerts belong to `watch()` runs.

### 13.4 Alerts

Credentials come only from environment variables; `scrapewatch.yml` says when and where.

| Channel | Environment variables | Delivery |
|---|---|---|
| telegram | `SCRAPEWATCH_TELEGRAM_BOT_TOKEN`, `SCRAPEWATCH_TELEGRAM_CHAT_ID` | Bot API `sendMessage`, HTML parse mode, 10 s timeout |
| slack | `SCRAPEWATCH_SLACK_WEBHOOK_URL` | incoming webhook, Block Kit text |
| email | `SCRAPEWATCH_SMTP_HOST`, `SCRAPEWATCH_SMTP_PORT` (587), `SCRAPEWATCH_SMTP_USER`, `SCRAPEWATCH_SMTP_PASSWORD`, `SCRAPEWATCH_EMAIL_FROM`, `SCRAPEWATCH_EMAIL_TO` (comma list), `SCRAPEWATCH_SMTP_STARTTLS` (true) | `smtplib`, plain text body, HTML report attached when under 2 MiB |
| webhook | `SCRAPEWATCH_WEBHOOK_URL`, `SCRAPEWATCH_WEBHOOK_SECRET` (optional) | POST JSON payload; header `X-Scrapewatch-Signature: sha256=<hmac of body>` when the secret is set |

Common: `SCRAPEWATCH_ALERT_ON` (comma list, overrides `alerts.on`). Message text (all
channels):

```
scrapewatch · books · HOLD
Blocked share 23.4% is above 20%. Row count 412 is 58% below baseline 980.
Records 412 (usable 390) · cost $0.41 · $0.00105 per usable record
Report: .scrapewatch/reports/books/2026-11-05T14-12-00_9a1b.html
```

Webhook payload is the `AlertPayload` model (section `alerts/base.py`):
`{schema_version, run_id, name, verdict, reasons, records, usable_records, blocked_share_pct,
cost_total, cost_currency, cost_per_usable_record, cost_per_1000_usable_records, report_path,
started_at, finished_at}`.
Delivery failures are logged, counted in `monitor_errors`, and never raise out of `finish()`.

Details fixed while building (item 15): the third message line ends with the headline cost of
section 11.2 ("$1.05 per 1,000 usable records" when the cost per usable record is below
0.01). Telegram sends the four lines with the first in bold (HTML escaped, link previews
off); Slack sends a header block and a mrkdwn section plus the plain text as fallback. Errors
never contain a URL (the Telegram token is part of its URL). `finish()` sends alerts after
the run is stored and stores the run again when a delivery failed, so the stored
`monitor_errors` is right. `alerts.channels: []` means every channel whose variables are
set; a listed channel without its variables reports "not configured". `scrapewatch alert
test [--channel C]` sends a payload named `scrapewatch-test` regardless of `alerts.on` and
exits 1 when nothing is configured or any delivery failed. Goldens:
`tests/fixtures/alerts/{payload,slack,telegram}.json`.

---

## 14. Failure policy

Monitoring fails open:

- Every `Watch.record_*` method is wrapped by `_guarded()`: it catches `Exception`,
  increments `counts.monitor_errors`, logs once per (module, exception type) at WARNING with a
  rate limit of one line per minute, and returns None. Integration hooks catch their own
  exceptions the same way and report them through `Watch.monitor_error(where, exc)`. The
  scraper's request, response or item is returned unchanged.
- Hooks do no network I/O and no blocking disk I/O: history writes are batched in memory and
  flushed in one transaction every 200 events or 2 seconds from the calling thread, with the
  flush itself guarded. Alerts and report rendering run only in `finish()`.
- `finish()` is guarded step by step: if the report fails, the summary is still stored; if
  alerts fail, the verdict is still returned. `finish()` always returns a Run.
- The guard never raises on odd bodies: undecodable bytes give label `unknown` (`ok` for
  a binary download under its own content type).
- Timeouts: the guard's regexes are bounded (loader rejects catastrophic patterns), the body
  window is capped, and `record_response` has a hard overhead ceiling checked by the test in
  section 15.

Publishing fails closed:

- `PublishGate.promote` requires a Verdict; `compute_verdict` returns hold when the checks
  engine raised, when rules could not be loaded, or when history could not be read and
  batch checks were configured.
- The CLI exits 3 on tool errors, which CI must treat as hold.

---

## 15. Overhead budget

Budget per response on the reference runner (ubuntu-latest, Python 3.12), measured by
`tests/perf/test_overhead.py` over 2,000 generated responses, p50 of per-call time:

| Path | Budget p50 | Test assertion (3× slack for noisy runners) |
|---|---|---|
| `record_response` with a 64 KiB HTML body, guard on, history batched | 1.5 ms | < 4.5 ms |
| `record_response` with guard disabled | 0.15 ms | < 0.45 ms |
| `record_record` with 10 fields, 3 normalizers, no schema | 0.2 ms | < 0.6 ms |
| `record_record` with JSON Schema (10 fields) | 0.5 ms | < 1.5 ms |
| Memory per stored event (in the flush queue) | 2 KiB | queue of 200 < 1 MiB |

Large inputs, measured on the machine of the night run of 23 December 2026 (four cores,
Python 3.12), not on the reference runner:

| Input | Measured | Test |
|---|---|---|
| A crafted page built to be slow (9,728 of them, 64 and 256 KiB) | slowest 0.14 s | `tests/guard/test_hostile_input.py`: under 0.25 s |
| A page of 20 MB (a list, tags, spaces, one script, bytes, JSON) | slowest 0.03 s; the guard reads its windows, not the page | same file: under 0.25 s |
| 10,000 factory pages in a row through one `Watch` | 56 s (5.6 ms a page, pages up to 150 KiB), memory 1.6 MiB above the start | same file: 1,000 pages keep under 1 KiB each |
| `scrapewatch check` on a CSV of 1,000,000 rows (seven columns, three cleaned fields, a key; `benchmarks/big_file.py`, `checks/results/2026-12-23-big-file/`) | 147 s, 756 MiB at the peak (100,000 rows: 15 s, 119 MiB) | `tests/perf/test_big_inputs.py`: time grows with the rows and no faster; under 2 KiB a row |

A file costs about 0.15 ms and 0.7 KiB a row. The memory is by the row because
every key (duplicates, the changed share) and every distinct text value (the statistics) is
kept until the end of the run; nothing in 0.3.0 changes that.

The test is marked `perf`, runs in CI, and writes its numbers to the test log (`pytest -s`)
and, when `SCRAPEWATCH_PERF_OUT` names a file, to that file as JSON; the benchmark item copies
real numbers into docs/benchmarks.md with the commit they came from. Two implementation
choices keep the budget (item 24): visible-text whitespace is collapsed with `str.split`
rather than a regex substitution, and the classifier never rescans the body for a marker
`extract_features` already searched (`Features.scanned_markers`, in memory only). The flush
queue holds each event as its `events` row (`history.store.event_row`, JSON included), about a
quarter of a live pydantic event. The Run
records `overhead_ms_p50` so a user can see the monitor's cost in their own report.

---

## 16. Privacy and security

- No telemetry, no update checks, no network calls except the alerts the user configured.
- Stored headers: only names in `redact.KEPT_HEADERS`; any name in `SENSITIVE_HEADERS` or
  matching `SENSITIVE_HEADER_RE` is dropped even if a rule asked for it. (`www-authenticate`
  matches the pattern, so it is not kept). URL-valued headers (`location`) are redacted like
  URLs.
- Cookies: names only, from both request and response.
- URLs: userinfo removed; query values whose key matches `SENSITIVE_QUERY_RE` become
  `[redacted]` in stored events, findings, reports and alerts. A key matches when it is one
  of `key`, `auth`, `sid`, `sig`, `hash`, `code`, `otp`, `jwt`, `pwd`, `pass`, `ticket`, or
  holds `token`, `secret`, `password`, `signature`, `credential`, `session`, `sessid`,
  `csrf`, `xsrf` or an api, access, private or auth key anywhere (`PHPSESSID`, `id_token`,
  `X-Amz-Signature`); a name that ends in `_type`, `_kind`, `_expires`, `_ttl` or `_count`
  says what kind of secret it is and is kept. The guard sees the original
  URL in memory only.
- Bodies: never stored; the guard keeps the body window in memory for the duration of one
  `record_response` call. `store_events: false` keeps only summaries and field stats.
- Records: `data` is stored only as field statistics and value hashes, not as values, with
  two exceptions: the three values per finding shown in the report, and the twenty most
  common text values of each field among the field statistics (`top_values_json`), which the
  categorical check compares. `keep_values: 0` removes both: findings carry counts only,
  batch findings name no value, and a hash (`sha256:` and 16 hex digits) stands in place of
  each common value, which is all the comparison needs. A baseline that holds runs from
  before and after the switch is compared both ways. Numbers stay as quantiles and bin
  edges, so the smallest and largest value of a numeric field are kept. Users scraping
  personal data should set `keep_values: 0`; the project's own recipes and fixtures
  contain none.
- Fixtures: features only, markers ≤ 200 characters, enforced by test.
- Dependencies: pip-audit in the full workflow; no `eval`, no `pickle`, YAML via
  `yaml.safe_load` only; JSON Schema `$ref` resolution is local-only (no remote refs).
- Secrets: gitleaks in the full workflow; alert credentials are read from the environment at
  send time and never logged.

---

## 17. Compatibility and versioning

- Python 3.11, 3.12, 3.13, 3.14 (3.10 left in 0.2.0: it reached its end of life in October
  2026). The core matrix runs on all four; the extras are tested on 3.12.
- Framework ranges: httpx ≥ 0.24 < 1; requests ≥ 2.28; playwright ≥ 1.40; scrapy ≥ 2.11;
  crawlee ≥ 1.0 < 2; pyarrow ≥ 15.
- Operating systems: Linux, macOS, Windows (the gate uses `os.replace` and a lock file that
  works on all three; no `fcntl`).
- Versioning: 0.x may change the API in a minor release with a changelog entry and a
  deprecation warning where feasible; from 1.0, semver. `SCHEMA_VERSION` (data model and
  history) and `rules_version` (guard rules, calendar) are independent. A history file with an
  older schema is migrated in place on open; a newer one raises `HistoryError` with the
  version it needs.

---

## 18. Benchmarks and sites

Live checks and benchmarks run only through `.github/workflows/checks.yml` (see
checks/README.md) and only against sites that are fine to name publicly: books.toscrape.com,
quotes.toscrape.com (including the JS and delayed variants), webscraper.io test sites,
scrapethissite.com, a few independent Shopify stores chosen at benchmark time (small
catalogues, public, no login), open-data portals and documentation sites. Never large
marketplaces or login-protected sites (D21). Every number in README or docs cites the
committed result directory it came from. Since 9 December 2026 public files name practice
sites only: any other site appears by category, and its name stays in the private battle
vault (docs/battle.md, "Public and private"; `tests/test_no_site_names.py`).
