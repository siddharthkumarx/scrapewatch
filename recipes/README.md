# Recipes

Runnable recipes on public practice sites, each monitored by scrapewatch. Every directory
has a README, `rules.yml` (data rules), `scrapewatch.yml` (history, report directory and a
cost model with assumed prices: put in your provider's) and `run.sh`.

| Recipe | Site | Shows |
|---|---|---|
| [`httpx_books/`](httpx_books/) | books.toscrape.com | `watch()` + httpx hooks, compression headers, data rules, publish gate |
| [`playwright_quotes/`](playwright_quotes/) | quotes.toscrape.com/js/ | Playwright listeners, browser time, the route blocker |
| [`scrapy_scrapethissite/`](scrapy_scrapethissite/) | scrapethissite.com/pages/simple/ | Scrapy extension, downloader middleware, item pipeline |
| [`any_language/`](any_language/) | books.toscrape.com | a curl + awk scraper, then `scrapewatch check` |

## Live runs

All four ran against the live sites through the checks workflow on 2026-11-07 (request
commit 1eb8261, every verdict pass: 100, 30, 250 and 60 records).
