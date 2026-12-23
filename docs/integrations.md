# Integrations

One line wires scrapewatch into each client. Every integration measures the compressed
bytes on the wire and never breaks a request: if monitoring fails, it counts the error and
the scraper carries on. With httpx there is a second line, for requests that fail before
any answer comes (see below).

The blocks below show that one line and leave out the rest: each needs the client's own
import (`import httpx` and so on), the matching extra (`pip install "scrapewatch[httpx]"`),
and `w`, the run from `with scrapewatch.watch("books", rules="rules.yml") as w:`. A
complete script for each client is in the [recipes](../recipes/). The `proxy` label is a
name from the `cost.proxies` table of `scrapewatch.yml` and is used for the cost only.

## httpx (sync or async)

```python
from scrapewatch.integrations import httpx as sw_httpx

client = httpx.Client(event_hooks=sw_httpx.hooks(w, proxy="datacenter"))
```

For `httpx.AsyncClient` the hooks are `sw_httpx.async_hooks(w, proxy="datacenter")`.

httpx calls its hooks for answers only. A timeout, a refused connection or a failed TLS
handshake raises in your code and never reaches them, so a run in which every request timed
out would record nothing. Hand such an error over yourself:

```python
try:
    r = client.get(url)
except httpx.RequestError as exc:
    sw_httpx.record_error(w, exc)
```

requests, Playwright and Scrapy report failed requests without this. Crawlee retries a
failed request itself and counts it in its own statistics; scrapewatch sees the answers
only. A run that records nothing at all (no response, no error, no record) is held, not
passed.

## requests

```python
from scrapewatch.integrations import requests as sw_requests

session = requests.Session()
sw_requests.mount(session, w, proxy="residential")
```

## Playwright, with the optional waste cutter

```python
from scrapewatch.integrations import playwright as sw_pw
from scrapewatch.waste import install_route_blocker

context = browser.new_context()
sw_pw.attach(context, w)
install_route_blocker(context, w)  # skips images, fonts, media and trackers; counts the bytes saved
```

With Playwright's async API, await `sw_pw.attach_async(context, w)` and
`install_route_blocker_async(context, w)` (from `scrapewatch.waste`) in their place.

The guard reads each document as the server sent it, before any script runs. A page that
only scripts fill in (an app shell with next to no text) is therefore labelled `empty`,
though the browser goes on to draw it. If your pages are of that kind, judge the run by its
records (`min_rows`, the row-count check) and raise `verdict.blocked_share_hold_pct` in
`rules.yml`, or turn the guard off for that scraper (`guard: {enabled: false}` in
`scrapewatch.yml`).

## Scrapy (`settings.py`)

```python
EXTENSIONS = {"scrapewatch.integrations.scrapy.ScrapewatchExtension": 0}
DOWNLOADER_MIDDLEWARES = {"scrapewatch.integrations.scrapy.ScrapewatchDownloaderMiddleware": 900}
ITEM_PIPELINES = {"scrapewatch.integrations.scrapy.ScrapewatchPipeline": 1000}
SCRAPEWATCH_RULES = "rules.yml"
```

The Scrapy extension, middleware and pipeline only record and check; they never close
the spider, so they run next to Spidermon's monitors.

## Crawlee for Python

```python
from scrapewatch.integrations import crawlee as sw_crawlee

crawler = BeautifulSoupCrawler(http_client=sw_crawlee.http_client(w))
sw_crawlee.attach(crawler, w)
```

## Any language

Write CSV, JSONL or Parquet and run `scrapewatch check`. CSV may be separated by commas,
semicolons, tabs (`.tsv` too) or `|`; JSON is one object per line, or one array of objects;
every file is read as UTF-8. Parquet needs `pip install "scrapewatch[parquet]"`. `check`
sends no alert: it answers with its exit code (0 pass, 1 warn, 2 hold, 3 error).

## Recipes

Runnable recipes on public practice sites, each run live on 8 December 2026:

| Recipe | Site | Verdict | Records (usable) | Responses | Wire bytes |
|---|---|---|---|---|---|
| [httpx_books](../recipes/httpx_books/) | books.toscrape.com, 5 pages | pass | 100 (100) | 5 | 28,584 |
| [playwright_quotes](../recipes/playwright_quotes/) | quotes.toscrape.com/js/, 3 pages | pass | 30 (30) | 15 | 175,198 |
| [scrapy_scrapethissite](../recipes/scrapy_scrapethissite/) | scrapethissite.com, 1 page | pass | 250 (250) | 2 | 14,165 |
| [any_language](../recipes/any_language/) | books.toscrape.com, 3 pages | pass | 60 (60) | none (a file check) | none |

Run summaries and reports: [recipes/README.md](../recipes/README.md).
