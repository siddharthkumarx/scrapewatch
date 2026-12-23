# Features

scrapewatch sits between your scraper and its output. Every response is labelled, every record
is checked against your rules and against earlier runs, and the run ends with one verdict:
**pass**, **warn** or **hold**. A held run never replaces the last good output. It runs locally,
needs no server or account, and sends nothing anywhere except the alerts you set up.

## Why scrapers need monitoring

1. **Refusals and empty pages are saved as data.** A scraper that only stops on an exception
   keeps a 403 block page, a 429, or a page past the end of a catalogue that answers HTTP 200
   with nothing on it. In the battle run of 9 December 2026, 235 of 247 refusals came with an
   error status, which the guard labels (naming the vendor where it can); 119 of the 360 problem pages answered 2xx,
   96 of them empty pages, which the row count of the run catches better than any page label
   ([the numbers](../README.md#battle-tested-on-real-sites)).
2. **A bad run overwrites a good file.** A run that half worked (pages past the end of a
   catalogue, a changed layout, a rate limit) replaces yesterday's good output, and nobody
   notices until a customer does.
3. **Messy values break numbers quietly.** Prices arrive as `£51.77`, `1.299,00 €` or
   `1,299`; titles carry `&amp;` and mojibake. Guessing turns them into wrong numbers.
4. **Nobody knows what a usable record cost.** Retries, blocked pages and refetches of pages
   that did not change are all paid for, and the proxy bill does not say which.

## What each feature does

- **Response guard.** Labels every response `ok`, `block`, `challenge`, `captcha`,
  `consent`, `login`, `rate_limit`, `empty`, `redirect`, `error_page` or `error`, and names the
  vendor: 55 rules in 0.3.0 (40 in 0.2.0, 33 in 0.1.0) for Cloudflare, Akamai, DataDome, HUMAN, Imperva,
  Kasada, AWS WAF, F5, the reCAPTCHA, hCaptcha and Turnstile widgets, plus generic rules, each
  with a test fixture ([guard-rules.md](guard-rules.md)). On real sites it is strong
  where the refusal carries an error status and weak on pages that answer 2xx: see
  [the battle numbers](../README.md#battle-tested-on-real-sites).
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
  as JSON ([a held run's report](../README.md#what-a-real-run-looks-like)).
- **Alerts.** Webhook (HMAC-SHA256 signed), Slack, Telegram and email, for the verdicts you
  choose (hold by default), using only the standard library.
- **Exit codes.** `scrapewatch check` exits `0` pass, `1` warn, `2` hold, `3` error, so cron
  and CI can stop on a bad run: the held check of the December run exited 2.

## How the guard recognises a block or captcha page

From the response's status, header names, cookie names, title and short text markers,
matched against a versioned rules file (55 rules in 0.3.0, 40 in 0.2.0, 33 in 0.1.0) and one test fixture per rule. It
never sends requests of its own to find out.

## How the cost per 1,000 usable records is worked out

Measured compressed bytes per response times your price per GB (or per request, or per
browser minute) for that proxy label, divided by the records that passed every check, times
1,000. Blocks, retries and empty pages raise it, which is the point.

## Overhead

On a GitHub Actions runner `record_response` took 1.095 ms (p50) for a 64 KiB page with the
guard on and 0.040 ms with it off, and a 10-field record took 0.087 ms to check (8 Dec 2026,
 [perf.json](../checks/results/2026-12-08-benchmark/benchmarks/output/perf.json)).

That is a typical page. A 64 KiB page built to make the guard's patterns slow (the hostile
pages of the 11 Dec audit) costs at most 6.2 ms in 0.2.0 (measured in the build sandbox,
13 Dec 2026), and a test holds each under 0.25 s; the audit measured 2.2 to 4.6 s of CPU for
such pages in 0.1.0's guard. So use 0.2.0 or later, not 0.1.0, if you scrape pages you do
not trust.

Monitoring errors are counted, never raised, so a fault in scrapewatch
does not stop your scraper.
