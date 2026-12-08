# Changelog

All notable changes are recorded here. The format follows Keep a Changelog; versions follow
the policy in docs/architecture.md section 17 (until 1.0, a minor version may change the API,
always with an entry here).

## Unreleased

## 0.1.0 (2026-12-08)

First release: 0.1.0rc1 with the README, its visuals and these changes.

### Fixed

- `scrapewatch check` lists a summary path once when `--json` names the file that `--report`
  writes beside the report.

### Changed

- The Scrapy recipe turns Scrapy's telnet console off.
- The benchmark checks robots.txt for every URL before fetching it, and records a held run
  (docs/benchmarks.md, section e).

## 0.1.0rc1 (2026-12-08)

First release candidate. Published as a draft GitHub release only, not on PyPI.

### Added

- `scrapewatch.watch()`: one context manager that records every response and record of a
  scraper run and finishes with a verdict: pass, warn or hold.
- Response guard: labels each response `ok`, `block`, `challenge`, `captcha`, `consent`,
  `login`, `rate_limit`, `empty`, `redirect`, `error_page` or `error`, from status, headers,
  cookie names, title and short markers. Rules are versioned YAML (`rules_version`
  2026.11.0) with one test fixture per rule; vendor rules for Cloudflare, Akamai, DataDome,
  HUMAN (PerimeterX), Imperva, Kasada, AWS WAF and the reCAPTCHA, hCaptcha and Turnstile
  widgets, plus generic rules. Detection only: no bypass of any kind.
- Data checks: JSON Schema or field rules (type, range, length, regex, allowed values,
  cross-field expressions, duplicates), and batch checks against the run's history (row
  count, coverage, distribution drift, changed share, unit errors such as x100 prices,
  currency mismatch).
- Publish gate: the output file (or directory) is replaced atomically only when the run
  passes; a held run leaves the last good output live. Crash recovery through a journal.
- Fix-or-flag cleaning: price, number, date, whitespace, HTML entities, tags, mojibake and
  URL normalizers. Each change is counted and shown; a value with more than one reading is
  flagged, never guessed.
- Cost meter: measured wire bytes per response, priced per proxy label, per GB, per request
  or per browser minute; cost per 1,000 usable records and a waste breakdown (retries,
  failed or blocked responses, unchanged refetches, blockable resources).
- Waste cutter (opt-in): Playwright route blocker with an allowlist and a tracker list,
  compression headers, conditional requests (ETag, Last-Modified) and in-run URL dedupe.
- Static HTML report and JSON summary per run; alerts by webhook (HMAC-signed), Slack,
  Telegram and email.
- Integrations: httpx (sync and async hooks), requests (adapter), Playwright (sync and
  async), Scrapy (extension, downloader middleware, item pipeline), Crawlee for Python.
- CLI: `scrapewatch check` for CSV, JSONL and Parquet files from scrapers in any language
  (exit codes 0 pass, 1 warn, 2 hold, 3 error), plus `guard`, `rules`, `report`, `history`,
  `cost`, `alert test` and `init`.
- Four runnable recipes on public practice sites (recipes/).
- Benchmarks from committed runs (docs/benchmarks.md).

### Changed before this release

- The values a run keeps for its report moved to `Run.evidence` (findings and fixes keep
  them in `values`), and the rules option that sets how many is now `keep_values`.
- `scrapewatch check` reports no cost: a file check sees records, not responses
  (docs/decisions.md D23).
