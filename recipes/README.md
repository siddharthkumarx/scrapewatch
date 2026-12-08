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

## Live run of 8 December 2026

All four ran against the live sites through the checks workflow on 2026-12-08 (request
commit f0b3561, results in
[`checks/results/2026-12-08-benchmark/recipes/`](../checks/results/2026-12-08-benchmark/recipes/); `log.txt` one level up has the
output and `meta.json` the exit codes, all 0).

| Recipe | Verdict | Records (usable) | Responses | Wire bytes | Values fixed by cleaners | Run summary |
|---|---|---|---|---|---|---|
| httpx_books (5 pages) | pass | 100 (100) | 5 | 28,584 | price 200 | [JSON](../checks/results/2026-12-08-benchmark/recipes/httpx_books/output/books/2026-12-08T14-55-25_ec43f68b.json) · [report](../checks/results/2026-12-08-benchmark/recipes/httpx_books/output/books/2026-12-08T14-55-25_ec43f68b.html) |
| playwright_quotes (3 pages) | pass | 30 (30) | 15 | 175,198 | none needed | [JSON](../checks/results/2026-12-08-benchmark/recipes/playwright_quotes/output/quotes/2026-12-08T14-55-25_ff6d3254.json) · [report](../checks/results/2026-12-08-benchmark/recipes/playwright_quotes/output/quotes/2026-12-08T14-55-25_ff6d3254.html) |
| scrapy_scrapethissite (1 page) | pass | 250 (250) | 2 | 14,165 | number 500 | [JSON](../checks/results/2026-12-08-benchmark/recipes/scrapy_scrapethissite/output/countries/2026-12-08T14-55-27_f2f53efe.json) · [report](../checks/results/2026-12-08-benchmark/recipes/scrapy_scrapethissite/output/countries/2026-12-08T14-55-27_f2f53efe.html) |
| any_language (3 pages) | pass | 60 (60) | none (a file check) | none | price 120, html_entities 7 | [JSON](../checks/results/2026-12-08-benchmark/recipes/any_language/output/summary.json) · [report](../checks/results/2026-12-08-benchmark/recipes/any_language/output/report.html) |

The figures are copied from those summaries (`counts.records`, `counts.usable_records`,
`counts.responses`, `counts.wire_bytes`, `counts.fixes_by_normalizer`). The Playwright
recipe's route blocker skipped 6 requests and estimated 368,640 bytes not downloaded
(`waste` in its summary; an estimate, labelled as one). An earlier live run of all four, on
2026-11-07 (request commit 1eb8261), also passed with 100, 30, 250 and 60 records.
