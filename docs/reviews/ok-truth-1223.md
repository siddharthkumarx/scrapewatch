# ok-truth-1223: when does scrapewatch say "ok" to something that is not ok?

**Continue here:** Stage B done (factory in `tests/factory/`), Stage C baseline committed
below. Next: fix "ok though bad" on pages (status classes, JSON errors, half pages, refusals
in the site's look), then on files (baseline for feeds that always warn, first runs that say
what was not compared), then the false alarms, then Stage A fixes, Stage D, EXTRA 1 to 3.

Night run of 23 Dec 2026 on branch `ok-truth-1223`, from `main` at e2b34ac (0.2.0, guard
rules 2026.12.4). No request went to any site: every page and file below is made up by the
factory, and the README's code blocks ran against a stand-in on 127.0.0.1.

## Where things stood before the work

Checks on `main` at e2b34ac, Python 3.12: ruff and mypy clean, 1,560 tests passed and 22
skipped, coverage 95.11%.

## Stage B: the factory

`tests/factory/` builds made-up server answers and made-up scraper files with a known truth:
335 good pages, 840 bad pages, 30 good files and 212 bad files, every pair of two factor
values at least once, a fixed seed, no network. `tests/factory/README.md` says what is in it
and how an answer is scored.

These numbers are about made-up cases. They say where the rules have holes; they are not a
measure of real sites and are not to be mixed with the battle numbers in `proof/`. Many good
pages here are hard on purpose (a forum thread that quotes a block message, a short page
with a captcha-guarded form), so the share of false alarms is far above what the battle runs
measured on real pages.

## Stage C: the baseline, before any fix

Code as on `main` (rules 2026.12.4). Reproduce with `uv run python -m tests.factory`.

### Pages

Bad pages: 840. Said ok though bad: 308 (36.7%).

| kind | pages | said ok though bad | right kind of problem | exact label |
|---|---|---|---|---|
| akamai_block | 30 | 5 | 20 | 11 |
| akamai_challenge | 30 | 1 | 27 | 21 |
| aws_waf | 30 | 4 | 24 | 20 |
| bot_notice | 30 | 9 | 14 | 4 |
| cf_block | 30 | 9 | 12 | 5 |
| cf_challenge | 30 | 9 | 20 | 14 |
| cf_turnstile | 30 | 0 | 30 | 26 |
| checkpoint | 30 | 14 | 11 | 0 |
| consent_wall | 30 | 13 | 17 | 10 |
| datadome | 30 | 3 | 27 | 26 |
| empty_list | 30 | 20 | 10 | 10 |
| f5 | 30 | 3 | 26 | 24 |
| firewall | 30 | 9 | 15 | 9 |
| half_page | 30 | 21 | 9 | 0 |
| hcaptcha_gate | 30 | 5 | 24 | 22 |
| human | 30 | 0 | 30 | 29 |
| imperva | 30 | 3 | 27 | 19 |
| json_empty | 30 | 30 | 0 | 0 |
| json_error | 30 | 30 | 0 | 0 |
| kasada | 30 | 8 | 12 | 4 |
| login_wall | 30 | 13 | 7 | 7 |
| maintenance | 30 | 10 | 20 | 6 |
| other_country | 30 | 21 | 5 | 5 |
| rate_limited | 30 | 9 | 16 | 10 |
| recaptcha_gate | 30 | 2 | 26 | 21 |
| server_denied | 30 | 10 | 10 | 5 |
| soft_404 | 30 | 20 | 10 | 8 |
| stale_cache | 30 | 27 | 3 | 0 |
| **all bad pages** | 840 | 308 | 452 | 316 |

| status | pages | said ok though bad | right kind of problem | exact label |
|---|---|---|---|---|
| 200 | 374 | 250 | 104 | 83 |
| 202 | 110 | 58 | 52 | 51 |
| 403 | 122 | 0 | 122 | 76 |
| 429 | 117 | 0 | 117 | 51 |
| 503 | 117 | 0 | 57 | 55 |
| **all bad pages** | 840 | 308 | 452 | 316 |

| look | pages | said ok though bad | right kind of problem | exact label |
|---|---|---|---|---|
| bare | 147 | 26 | 108 | 81 |
| megasite | 284 | 162 | 100 | 61 |
| padded | 145 | 30 | 99 | 70 |
| site | 264 | 90 | 145 | 104 |
| **all bad pages** | 840 | 308 | 452 | 316 |

Good pages: 335. Said bad though ok: 76 (22.7%).

| kind | pages | said bad though ok | exact label (ok) |
|---|---|---|---|
| api_item | 30 | 0 | 30 |
| api_list | 30 | 0 | 30 |
| article | 31 | 2 | 29 |
| feed | 30 | 0 | 30 |
| forum | 31 | 20 | 11 |
| plain_html | 31 | 5 | 26 |
| product | 31 | 9 | 22 |
| reference | 30 | 12 | 18 |
| search | 30 | 9 | 21 |
| shop_listing | 30 | 11 | 19 |
| table | 31 | 8 | 23 |
| **all good pages** | 335 | 76 | 259 |

| length | pages | said bad though ok | exact label (ok) |
|---|---|---|---|
| huge | 78 | 5 | 73 |
| long | 83 | 11 | 72 |
| medium | 85 | 17 | 68 |
| short | 89 | 43 | 46 |

| rule that fired on a good page | pages |
|---|---|
| generic.empty.no_results | 12 |
| hcaptcha.captcha | 12 |
| imperva.block | 11 |
| turnstile.captcha | 9 |
| generic.error_page.soft_404 | 8 |
| recaptcha.captcha | 8 |
| datadome.captcha | 7 |
| generic.consent.wall | 7 |
| cloudflare.turnstile | 1 |
| imperva.challenge | 1 |

Slowest page: 5.5 ms (good-0059, 47,745 bytes). Pages where Watch and classify() disagree: 0.

### Files

Bad files went through `scrapewatch check --promote-to`. "Went live" is what the gate
published: a warn publishes by default.

Bad files: 212. Said ok though bad (verdict pass): 48. Went live: 115.

One defect per file:

| defect | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| constant | 3 | 1 | 2 | 0 | 3 | 1 |
| currency_changed | 3 | 1 | 1 | 1 | 2 | 1 |
| duplicates | 3 | 0 | 3 | 0 | 3 | 2 |
| empty_column | 3 | 0 | 1 | 2 | 1 | 3 |
| encoding_broke | 3 | 1 | 0 | 2 | 1 | 2 |
| future_dates | 3 | 1 | 2 | 0 | 3 | 0 |
| half_rows | 3 | 1 | 1 | 1 | 2 | 1 |
| million_rows | 3 | 0 | 3 | 0 | 3 | 3 |
| no_row | 3 | 0 | 0 | 3 | 0 | 3 |
| one_row | 3 | 1 | 0 | 2 | 1 | 2 |
| price_x100 | 3 | 1 | 1 | 1 | 2 | 1 |
| renamed | 3 | 1 | 0 | 2 | 1 | 2 |
| yesterday_rows | 3 | 1 | 2 | 0 | 3 | 0 |

Every file with the defect (alone or with a second one):

| defect | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| constant | 31 | 10 | 14 | 7 | 24 | 6 |
| currency_changed | 34 | 10 | 6 | 18 | 16 | 9 |
| duplicates | 31 | 4 | 21 | 6 | 25 | 9 |
| empty_column | 37 | 8 | 6 | 23 | 14 | 13 |
| encoding_broke | 36 | 4 | 8 | 24 | 12 | 2 |
| future_dates | 34 | 11 | 16 | 7 | 27 | 0 |
| half_rows | 31 | 11 | 10 | 10 | 21 | 4 |
| million_rows | 12 | 0 | 8 | 4 | 8 | 9 |
| no_row | 6 | 0 | 0 | 6 | 0 | 3 |
| one_row | 25 | 7 | 0 | 18 | 7 | 8 |
| price_x100 | 35 | 8 | 14 | 13 | 22 | 2 |
| renamed | 37 | 4 | 0 | 33 | 4 | 13 |
| yesterday_rows | 36 | 10 | 15 | 11 | 25 | 3 |

| history | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| first | 70 | 42 | 4 | 24 | 46 | 5 |
| flawed | 65 | 6 | 30 | 29 | 36 | 12 |
| steady | 77 | 0 | 33 | 44 | 33 | 34 |

| rules | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| full | 76 | 9 | 23 | 44 | 32 | 25 |
| none | 66 | 29 | 15 | 22 | 44 | 12 |
| quickstart | 70 | 10 | 29 | 31 | 39 | 14 |

Good files: 30. Said bad though ok: 10 (a feed with two empty titles a day is right to warn and wrong to be held).

| kind | files | pass | warn | held | said bad though ok |
|---|---|---|---|---|---|
| bom | 3 | 1 | 2 | 0 | 1 |
| busy_day | 3 | 1 | 2 | 0 | 1 |
| extra_column | 3 | 1 | 2 | 0 | 1 |
| growth | 3 | 1 | 2 | 0 | 1 |
| gzip | 3 | 1 | 2 | 0 | 1 |
| next_day | 3 | 1 | 2 | 0 | 1 |
| quoted | 3 | 2 | 1 | 0 | 1 |
| reordered | 3 | 1 | 2 | 0 | 1 |
| sale | 3 | 1 | 2 | 0 | 1 |
| shrink | 3 | 1 | 2 | 0 | 1 |
| **all good files** | 30 | 11 | 19 | 0 | 10 |

| history | files | pass | warn | held | said bad though ok |
|---|---|---|---|---|---|
| first | 10 | 10 | 0 | 0 | 0 |
| flawed | 10 | 1 | 9 | 0 | 0 |
| steady | 10 | 0 | 10 | 0 | 10 |
| **all good files** | 30 | 11 | 19 | 0 | 10 |

| what a good file was told | files |
|---|---|
| N% of scraped_at values were never seen before (e.g. '...'). | 9 |
| N% of N records seen in the previous run changed. | 5 |

Slowest file: 6.6 s (file-bad-0052, 40,000 rows read).

### What the baseline says

Pages:

1. A refusal with status 200 or 202 that sits inside a longer page is `ok`. The rules for a
   success status ask for little visible text, so a block notice in the shop's own header
   and footer passes. 308 of 840 bad pages; 250 of them at status 200.
2. JSON is never read: an error object, a GraphQL `errors` list or a listing with no rows
   and status 200 is `ok` (60 of 60).
3. Half a page is `ok` (21 of 30), whether it stops inside a tag, inside a script or after
   an item, and when `Content-Length` says more bytes were promised.
4. A refusal with status 503 gets the label `error_page`, not a refusal label: the problem
   is seen, the kind is wrong.
5. Good pages: a short page with a captcha-guarded form is `captcha` (29 pages), a cart
   badge or table cell that says "0 items" makes a short page `empty` (12), a forum post
   that quotes an incident message is `block` (11), a cookie bar on a short page is
   `consent` (7).

Files:

1. A feed with a date column that changes every run (`scraped_at`) warns on every run from
   the fourth on: "100% of scraped_at values were never seen before" and "100% of records
   changed". 10 of 10 good files with a steady history.
2. A feed that warns every day never gets a baseline, because only passing runs count. For
   that feed nothing is compared: 36 of 65 bad files went live, 6 with verdict pass.
3. On a first run nothing can be compared, and the output says "All checks passed". 42 of
   the 48 passes on bad files are first runs.
4. Dates in the future cannot be caught by any rule (0 of 34 named).
5. Rows from yesterday under today's date are caught only when `changed_share.warn_below_pct`
   is set, and then only when no date column changes.

## Stage A: the new user

(to be filled in as the fixes land)

## Stage D: the audit of 11 December

(to be filled in)

## Decisions for Siddharth

(to be filled in)
