# ok-truth-1223: when does scrapewatch say "ok" to something that is not ok?

**Continue here:** done. Stages A to D, EXTRA 1 to 3, both outside rounds and the gate
are finished and pushed. What is left is Siddharth's: read "Decisions for Siddharth", then
the release lines under "EXTRA 3".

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

## Stage C: pages, after the fixes

Guard rules 2026.12.5 (53 rules, 40 before). What changed and why is in
`docs/guard-rules.md`, section "Pages that got `ok` though they were not", and in the
CHANGELOG.

### The factory was corrected first

Four things in the first factory were wrong about real pages, so its truth was fixed before
any rule was changed. The baseline above is the first factory's; the "before" columns below
are the corrected factory on `main`'s code (318 of 840, not 308), so before and after are
counted on the same pages.

1. A site's frame is built from plain `div`s (`site-header`, `main-nav`, `footer`) on about a
   third of the pages, not always from `header`, `nav` and `footer`.
2. On a hand-written page the captcha widget sits in a form that has a field to fill in.
3. An interstitial that is nothing but a script (four vendors) is not put inside a shop's
   frame: no site serves it that way.
4. A page of another country is asked for by a URL that names a country, a language or a
   currency. A URL that names none, and an answer from another site, stay in as known limits.

### Before and after

"Before" is `main` at e2b34ac (rules 2026.12.4), "after" is this branch, both on the
corrected factory, seed 1223: `uv run python -m tests.factory --pages`.

**Said ok though bad: 318 of 840 before, 38 after. Said bad though ok: 76 of 335 before, 13
after. Exact label right: 291 of 840 bad pages before, 759 after.**

Bad pages, by kind (840 pages; `ok though bad` and `exact label`, before -> after):

| kind | pages | said ok though bad: before | after | exact label: before | after |
|---|---|---|---|---|---|
| akamai_block | 30 | 4 | 0 | 11 | 30 |
| akamai_challenge | 30 | 1 | 0 | 20 | 30 |
| aws_waf | 30 | 5 | 0 | 16 | 30 |
| bot_notice | 30 | 12 | 0 | 5 | 17 |
| cf_block | 30 | 12 | 0 | 6 | 23 |
| cf_challenge | 30 | 6 | 0 | 12 | 30 |
| cf_turnstile | 30 | 4 | 0 | 20 | 30 |
| checkpoint | 30 | 13 | 0 | 0 | 30 |
| consent_wall | 30 | 16 | 0 | 9 | 30 |
| datadome | 30 | 4 | 0 | 22 | 30 |
| empty_list | 30 | 15 | 0 | 15 | 30 |
| f5 | 30 | 7 | 0 | 21 | 30 |
| firewall | 30 | 10 | 0 | 5 | 30 |
| half_page | 30 | 25 | 0 | 0 | 30 |
| hcaptcha_gate | 30 | 5 | 0 | 18 | 30 |
| human | 30 | 2 | 0 | 26 | 30 |
| imperva | 30 | 1 | 0 | 16 | 30 |
| json_empty | 30 | 30 | 16 | 0 | 14 |
| json_error | 30 | 30 | 0 | 0 | 30 |
| kasada | 30 | 14 | 0 | 4 | 30 |
| login_wall | 30 | 12 | 0 | 9 | 30 |
| maintenance | 30 | 12 | 0 | 5 | 18 |
| other_country | 30 | 19 | 8 | 8 | 22 |
| rate_limited | 30 | 9 | 0 | 12 | 25 |
| recaptcha_gate | 30 | 2 | 0 | 17 | 30 |
| server_denied | 30 | 8 | 0 | 5 | 30 |
| soft_404 | 30 | 14 | 0 | 9 | 24 |
| stale_cache | 30 | 26 | 14 | 0 | 16 |
| **all bad pages** | 840 | 318 | 38 | 291 | 759 |

| status | pages | said ok though bad: before | after | exact label: before | after |
|---|---|---|---|---|---|
| 200 | 378 | 242 | 38 | 92 | 332 |
| 202 | 123 | 76 | 0 | 42 | 119 |
| 403 | 112 | 0 | 0 | 64 | 94 |
| 429 | 107 | 0 | 0 | 38 | 97 |
| 503 | 120 | 0 | 0 | 55 | 117 |
| **all bad pages** | 840 | 318 | 38 | 291 | 759 |

| look | pages | said ok though bad: before | after | exact label: before | after |
|---|---|---|---|---|---|
| bare | 164 | 29 | 0 | 86 | 155 |
| megasite | 251 | 142 | 21 | 54 | 221 |
| padded | 189 | 51 | 0 | 74 | 177 |
| site | 236 | 96 | 17 | 77 | 206 |
| **all bad pages** | 840 | 318 | 38 | 291 | 759 |

Good pages, by kind (335 pages; `said bad though ok`, before -> after):

| kind | pages | before | after |
|---|---|---|---|
| api_item | 30 | 0 | 0 |
| api_list | 30 | 0 | 0 |
| article | 31 | 3 | 0 |
| feed | 30 | 0 | 0 |
| forum | 31 | 20 | 4 |
| plain_html | 31 | 5 | 0 |
| product | 31 | 7 | 0 |
| reference | 30 | 12 | 9 |
| search | 30 | 10 | 0 |
| shop_listing | 30 | 11 | 0 |
| table | 31 | 8 | 0 |
| **all good pages** | 335 | 76 | 13 |

| rule that fired on a good page | before | after |
|---|---|---|
| generic.empty.no_results | 12 | 4 |
| hcaptcha.captcha | 12 | 0 |
| imperva.block | 11 | 0 |
| turnstile.captcha | 9 | 0 |
| recaptcha.captcha | 8 | 0 |
| generic.error_page.soft_404 | 8 | 9 |
| generic.consent.wall | 7 | 0 |
| datadome.captcha | 7 | 0 |
| cloudflare.turnstile | 1 | 0 |
| imperva.challenge | 1 | 0 |

Slowest page before: 6.8 ms (bad-0264, 37,361 bytes). Pages where Watch and classify() disagree: 0.
Slowest page after: 14.8 ms (good-0001, 148,259 bytes). Pages where Watch and classify() disagree: 0.

### Read these numbers with care

- The rules were written while looking at these pages. 38 of 840 is how many are left on the
  pages the fixes were made for, not a rate on pages nobody has seen. Five other seeds of
  the same factory (other combinations, the same pools of words) gave 31 to 39 of 840 said
  ok though bad, all in the three kinds below, and 8 to 16 false alarms of about 340. Before
  the last round of fixes each of those seeds also showed one or two misses of another kind:
  a wording the phrase lists did not have, or an encoding nobody declared. Those were fixed
  at the cause where there was one (a leading "please", a title read in legacy encodings,
  bodies that would not decode) and by a longer list where there was none. A sixth seed
  would find another wording.
- They are counts on made-up pages. They are never to be quoted beside the battle numbers
  of real sites, and no battle run has been made with rules 2026.12.5.
- `tests/guard/test_ok_though_bad_pages.py` holds one hand-written page of every kind that
  was found, and good pages that look close to them.

### The 38 that are left, and why they stay

| kind | left | what one answer cannot show |
|---|---|---|
| json_empty | 16 | A bare `[]` or `{}`, or an empty list without a count: the honest end of a paged list looks the same. A row-count rule (`min_rows`) or `guard.expect_items` is the tool. |
| stale_cache | 14 | An old copy that says `Age: 93600` or carries yesterday's `Date`. How old is too old depends on the data; a copy the cache itself marks as stale is caught. |
| other_country | 8 | A site that adds `/de-de/` to a URL that named no country (4), and an answer from another site (4). Which country was wanted is not in the request. |

### The 13 false alarms that are left

- 9 reference pages about a status code, titled like "404 Not Found - HTTP reference":
  `generic.error_page.soft_404` calls a title with the error as a whole part a soft 404 at
  any page length (the choice of rules 2026.12.4, kept; narrowing it broke nine of your
  tests and would let real soft 404s through). 8 before, plus one page another rule took
  before.
- 4 short forum threads whose first heading is a shop platform's empty-state sentence
  (`generic.empty.no_results`; 12 before).
- On other seeds: a short forum thread titled "We value your privacy - Help forum" is a
  consent wall (one or two per seed; the same under rules 2026.12.4).

### What it costs

One `classify()` of the 64 KiB benchmark page: about 2.4 to 2.5 ms on this machine against
2.3 to 2.4 ms on `main` (lowest of 200 runs each; the budget test allows 4.5 ms). The page's
own text is measured only when a rule asks for it. A long page that opens with more script
than the first window holds is read once more, up to 256 KiB: the slowest factory page took
15 ms (148 KB). After the reviewer's fixes, with nothing else running: 1.73 ms against 1.56 on
`main` with Python 3.12, 1.83 against 1.59 with 3.11 (the middle of 300 runs each).

## Stage C: files, after the fixes

What changed is in the CHANGELOG under 0.3.0 and in `docs/architecture.md` sections 8 and
12.3; one small feed per cause is in `tests/checks/test_ok_though_bad_files.py`.

**Said ok though bad (verdict pass): 48 of 212 before, 36 after. Went live (pass or warn): 115
before, 76 after (78 before the reviewer's finds at the gate; the table below is the run
after them). Good files that were warned though nothing was wrong: 10 of 30 before, 1
after.** Same seed, same files, `uv run python -m tests.factory --files --big 20000`. The
"full" rules of the factory gained two lines that 0.2.0 could not read, as a careful user
would add them after the upgrade: `max_days_ahead: 1` on the scrape date and
`ignore: [scraped_at]` under `batch.changed_share`.

Bad files: 212. Said ok though bad (verdict pass): 36. Went live: 76.

One defect per file:

| defect | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| constant | 3 | 1 | 0 | 2 | 1 | 2 |
| currency_changed | 3 | 1 | 1 | 1 | 2 | 1 |
| duplicates | 3 | 0 | 3 | 0 | 3 | 3 |
| empty_column | 3 | 0 | 1 | 2 | 1 | 3 |
| encoding_broke | 3 | 0 | 1 | 2 | 1 | 3 |
| future_dates | 3 | 1 | 2 | 0 | 3 | 1 |
| half_rows | 3 | 1 | 0 | 2 | 1 | 2 |
| million_rows | 3 | 0 | 0 | 3 | 0 | 3 |
| no_row | 3 | 0 | 0 | 3 | 0 | 3 |
| one_row | 3 | 1 | 0 | 2 | 1 | 2 |
| price_x100 | 3 | 1 | 0 | 2 | 1 | 2 |
| renamed | 3 | 1 | 0 | 2 | 1 | 2 |
| yesterday_rows | 3 | 2 | 1 | 0 | 3 | 1 |

Every file with the defect (alone or with a second one):

| defect | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| constant | 31 | 5 | 1 | 25 | 6 | 14 |
| currency_changed | 34 | 8 | 5 | 21 | 13 | 13 |
| duplicates | 31 | 0 | 20 | 11 | 20 | 19 |
| empty_column | 37 | 6 | 6 | 25 | 12 | 19 |
| encoding_broke | 36 | 0 | 7 | 29 | 7 | 18 |
| future_dates | 34 | 10 | 10 | 14 | 20 | 12 |
| half_rows | 31 | 9 | 8 | 14 | 17 | 13 |
| million_rows | 12 | 0 | 0 | 12 | 0 | 11 |
| no_row | 6 | 0 | 0 | 6 | 0 | 3 |
| one_row | 25 | 5 | 1 | 19 | 6 | 12 |
| price_x100 | 35 | 6 | 3 | 26 | 9 | 15 |
| renamed | 37 | 4 | 0 | 33 | 4 | 18 |
| yesterday_rows | 36 | 10 | 10 | 16 | 20 | 13 |

| history | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| first | 70 | 34 | 10 | 26 | 44 | 8 |
| flawed | 65 | 0 | 18 | 47 | 18 | 49 |
| steady | 77 | 2 | 12 | 63 | 14 | 47 |

| rules | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| full | 76 | 4 | 11 | 61 | 15 | 57 |
| none | 66 | 24 | 12 | 30 | 36 | 16 |
| quickstart | 70 | 8 | 17 | 45 | 25 | 31 |

Good files: 30. Said bad though ok: 1 (a feed with two empty titles a day is right to warn and wrong to be held).

| kind | files | pass | warn | held | said bad though ok |
|---|---|---|---|---|---|
| bom | 3 | 2 | 1 | 0 | 0 |
| busy_day | 3 | 2 | 1 | 0 | 0 |
| extra_column | 3 | 2 | 1 | 0 | 0 |
| growth | 3 | 2 | 1 | 0 | 0 |
| gzip | 3 | 1 | 2 | 0 | 1 |
| next_day | 3 | 2 | 1 | 0 | 0 |
| quoted | 3 | 2 | 1 | 0 | 0 |
| reordered | 3 | 2 | 1 | 0 | 0 |
| sale | 3 | 2 | 1 | 0 | 0 |
| shrink | 3 | 2 | 1 | 0 | 0 |
| **all good files** | 30 | 19 | 11 | 0 | 1 |

| history | files | pass | warn | held | said bad though ok |
|---|---|---|---|---|---|
| first | 10 | 10 | 0 | 0 | 0 |
| flawed | 10 | 0 | 10 | 0 | 0 |
| steady | 10 | 9 | 1 | 0 | 1 |
| **all good files** | 30 | 19 | 11 | 0 | 1 |

| what a good file was told | files |
|---|---|
| N% of N records seen in the previous run changed. scraped_at had new values on every earlier run: if that is a | 1 |

Slowest file (big files cut to 20,000 rows for this table; the true million is in
EXTRA 2): 6.4 s (file-bad-0052, 40,000 rows read).

### The causes, and what was done

1. **A feed that warns on every run was never compared with its history.** Baselines took
   passing runs only, so a feed with two empty titles a day had none, for ever: 36 of the 65
   bad files with such a history went live. Now the runs that ended in pass or warn are the
   baseline when fewer than three passed, and the run says so. 18 still go live, all with a
   warning that names a cause.
2. **The scrape date warned on every run.** "100% of scraped_at values were never seen
   before" was told to every good file with a history, so the warning that did mean
   something was one of two on every run. A column that is new on every run is no longer a
   category.
3. **A column that turned constant, a number column that turned into text and text in the
   wrong encoding had no check** unless a rule named the field. `batch.constant`,
   `batch.numeric_share` and `batch.encoding` need no rule.
4. **Prices times 100 were held only when the rules named the field** under
   `batch.unit_error.fields`. A field cleaned with `price` is one.
5. **A million rows where 400 were usual was a warning.** Above ten times the baseline it is
   a hold.
6. **A CSV without rules had no numbers**, so nothing compared its prices with earlier
   runs. Numbers written as text have statistics now.
7. **Dates in the future could not be said in the rules.** `max_days_ahead` and
   `max_age_days` can.
8. **Every price "N/A" was a warning**, and the file went live. A required field that is
   not of its type makes the record unusable, so that file has no usable record and is held.

### What is left, and why

- **34 of the 36 are first runs.** A first file has nothing to be compared with: half the
  rows, yesterday's rows, prices times 100 and one constant column all look like a feed that
  is simply like that. What scrapewatch can do is say that nothing was compared (Stage A),
  and it does not call the fourth run's baseline "passing" when it is not.
- **2 are yesterday's rows under today's date with no rules at all**: without a `key` no
  record can be followed from one run to the next.
- **Went live with a warning that names the cause** (40 files): duplicates (a warning by
  default, `duplicates_hold_pct` makes it a hold), 45% of the rows gone (the hold starts
  above 50%), prices times 100 in a feed without rules (a shifted distribution warns), and
  everything a feed with the quick-start rules and a scrape date does, where every record
  counts as changed until `batch.changed_share.ignore` names the date. These thresholds are
  yours; see "Decisions for Siddharth".
- **The 1 false alarm**: the quick-start rules on a feed with a scrape date. "100% of 393
  records seen in the previous run changed. scraped_at had new values on every earlier run:
  if that is a scrape time, name it under batch.changed_share.ignore."

## Stage A: the new user

The wheel and the sdist were built and installed into empty environments on Python 3.11,
3.12, 3.13 and 3.14. Every command and code block of the README, `docs/integrations.md` and
`recipes/` was run as written; where a block reads a public site, it read a stand-in on
127.0.0.1 with the same pages, because this run makes no request to any site. Not run: the
install from git over the network, `playwright install chromium`, and anything on a real
Windows machine (Windows is "on paper": the code was read for it, and the fixes are tested
by making Linux behave the same way).

What worked as written: both installs on all four versions, `twine check --strict`, the
README's check and promote flow with its exit codes, all four recipes, every `--help`.

What failed or surprised, and what was done. Each fix has a test in
`tests/cli/test_new_user.py` unless another file is named.

| # | What a new user met | Done |
|---|---|---|
| 1 | **A held run ended with exit code 1 ("warn") on a console that is not UTF-8.** The summary holds `·` and `…` and quotes values; on cp437, cp1252 or `LANG=C` printing it raised after the verdict was reached, and Python's exit code 1 went to the pipeline. A hold that reads as a warn publishes with `--promote-to` already done, but a cron job that tests `$? -ge 2` goes on. | Fixed: the console prints what it cannot encode as escapes; the exit code is the verdict's. |
| 2 | Any other fault inside scrapewatch ended with exit 1 too. | Fixed: exit 3 and one `error:` line. |
| 3 | The quick-start rules published a file in which every price was "N/A" (a warning). | Fixed in Stage C (a required field of the wrong type makes the record unusable: hold). |
| 4 | `guard classify` on a saved response: a byte order mark before `HTTP/` turned a saved 403 into "status 200, ok"; with `curl -i -L` the first header block was read, not the last; the status it judged was never printed. | Fixed; the last line is now `status: 403 (from the file)`, `(from --status)` or `(assumed: ...)`. |
| 5 | Runs 1 to 3 printed "All checks passed" though nothing was compared with history. | Fixed: "Not compared with earlier runs. No baseline yet: 0 of 3 passing runs." stands under it. README says it too. |
| 6 | `findings: hold 0 · warn 0 · info 0` stood above a batch finding that held the run. | Fixed: the line counts what the verdict counts. |
| 7 | **`keep_values: 0` "keeps no record values at all" (README) was not true**: history kept each text field's twenty most common values, and batch findings quoted values. | Fixed in code, not in the sentence: hashes are stored, the comparison works on them, findings name no value. |
| 8 | "fixes: price 60" beside a published file that still held `£10.99`. | The line says "(cleaned for the check; the file is not changed)"; README says the file is published as written. |
| 9 | The Scrapy recipe said a short page "is held rather than shipped"; Scrapy had written the file and exited 0. | README of the recipe corrected, with the way to gate the file. Code unchanged. |
| 10 | `check` sends no alert, the README read as if it did. | README and docs say so. Not built: see Decisions. |
| 11 | An honest 404 is `ok`; only `docs/guard-rules.md` said so. | README FAQ "What does `ok` not tell me?". |
| 12 | With Playwright, an app shell that scripts fill in is `empty`, so a run on such a site is held ("Blocked share 100%"). The same on `main` and in 0.2.0. | Written into the README and `docs/integrations.md` with what to set. Not changed: see Decisions. |
| 13 | `docs/integrations.md` blocks had no imports and no `w`; the async names were missing. | One paragraph and three sentences added. |
| 14 | Quick start: `parse` undefined, the block needs the `[httpx]` extra, cost is 0 until prices are set, `init` was not mentioned. | Sentences added. |
| 15 | `init --dir sub` told the user to validate `rules.yml` (the wrong path); `check` ignored `rules:` in `scrapewatch.yml`. | Fixed both. |
| 16 | `python -m scrapewatch` did not exist; bare `scrapewatch` exited 3; nine options had no help text. | Fixed. |
| 17 | A semicolon CSV, a `.tsv`, UTF-16 text. | Fixed in Stage C. One JSON object over several lines now gets a message that says what is read. |
| 18 | The sdist shipped tests of `docs/`, `recipes/` and `scripts/`, which it does not hold: 2 files failed to import and 17 tests failed. | Those seven files are left out of the sdist and three single tests skip themselves; the shipped tests pass from an unpacked sdist (run by hand; `tests/test_packaging.py` checks the file list). |
| 19 | `--report` and `--json` together write two summaries. | By design; the option's help says so now. |

Windows, on paper:

| What | Done |
|---|---|
| A console in cp437 or cp1252 | Row 1. `history show` writes ASCII-only JSON when the output is not UTF-8, so `> run.json` gives valid JSON. |
| Rules, settings or JSON Schema saved as "ANSI" or UTF-16 | Was a traceback; now "is not UTF-8 text (save it as UTF-8)", exit 3. |
| No time zone data (`assume_tz: Europe/Berlin` without the `tzdata` package) | Every date was flagged one by one with no reason. Now the rules file is refused with a sentence that names `pip install tzdata`. tzdata was not made a dependency (decision D7 keeps the core at four packages). |
| The live file is open in another program when the gate replaces it | The replace is tried again for about two seconds on Windows. If the file stays in use the command ends with exit 3, the old file stays live, and the next run finishes the promotion (tested with a stand-in for the error). |
| A Parquet file kept open after reading | Closed now. |
| A run named `con`, `nul`, `com1` | The report directory gets `_` before the name. |
| A run id used as a directory name | A run id with `/`, `\`, `:` or `..` is refused by the gate. |
| Line endings, the commit hook | `.gitattributes` keeps LF in every checkout; the hook falls back to `python` when there is no `python3`. |
| `echo $?`, `./run.sh` | README names `%ERRORLEVEL%` and `$LASTEXITCODE`, and Git Bash or WSL for the recipes. |
| Colours | The command line prints none. |
| Not done | Windows is not in CI; the README now says "tested on Linux only so far". `pyproject.toml` still says "OS Independent". cp437 mojibake in data is not recognised by `batch.encoding` (cp1252 and Latin-1 are). |

## Stage D: the audit of 11 December

The twelve points that need no live run. `docs/audit-followup.md` has the full row for each;
this is the short form. No battle run was made, nothing was dispatched, and no number in
`proof/` was typed: where a file there changed, its own script wrote it from the committed
run files.

| Point | Now | What was done |
|---|---|---|
| W-05 | decided | The headline keeps counting HTTP 429. The rate without them already stands beside it in every run. A headline with another base could not be compared with any published run. |
| W-07 | partly | **The rule is code**: `battle/unseen.py` says which pages count as unseen (no earlier stored run read the site; the labels are the run's own; a truth from review is signed). Every run file from the next run on gets an `unseen` part with its own rates; the README prints it when it holds pages. The review queue and pair files no longer show the guard's label. Left: the next run, new sites on the list (every present site has been read), and signed labels in the vault. |
| W-10 | owner | Not added: a fifth page per site is 1,000 more requests a week and needs a survey run. |
| W-20 | decided | `fixes_by_normalizer` keeps its counts until 1.0 (JSON stays as it is); the command line now says what the number is. |
| W-24 | fixed | The README states the 417 sites the Terms screen left out beside the rates, and what that selection means. The page count guessed from it is no longer written. |
| W-25 | partly | A run file carries `run.revisions` (time and label set of every computation) from the next run on. The published files and `proof/rescored/` are untouched. |
| W-26 | fixed | The public disagreements issue: kind, truth, label and rule only; groups under five pages are added up. |
| W-27 | fixed | `proof/README.md` gives intervals where it said "at most" (regenerated by `scripts/visuals/proof.py`; same counts). |
| W-29 | fixed | An email address in a stored URL becomes `[email]`. A phone number is not touched: nothing tells it from a product number. |
| W-31 | decided | No option to write cleaned records: the gate publishes the bytes it checked. |
| W-33 | decided | `requires-python` and the lock both say `>=3.11` (a test keeps them equal); the lock resolves for 3.11.5 on, with its reason in `pyproject.toml`. |
| W-34 | fixed | The README has no coverage badge; a test keeps it so. |

Closed: 5 fixed (W-24, W-26, W-27, W-29, W-34) and 4 decided (W-05, W-20, W-31, W-33).
Left: W-07 and W-25 need the next live run and the vault, W-10 needs the owner's yes.

## EXTRA 1: a fixed part of the factory in the normal tests

`tests/factory/test_fixed_part.py`, about 15 seconds in the normal run (27 s of processor
time, in three programs side by side; a machine with one core needs about 28 s).

- Pages: all 1,175. The 318 bad pages that 0.2.0 called ok are listed by id in
  `tests/factory/known.json`; 283 of them must be flagged, and the 38 pages that are still
  called ok are listed as known limits (json_empty 16, stale_cache 14, other_country 8).
- Files: the 115 bad files that 0.2.0 published and the 30 good files. 39 of the 115 must
  stay held (37 before the reviewer's finds); the 76 that still go live are listed (40 with
  a warning, 36 without a word, 34 of those on a first run).
- Both directions fail the test: a fixed case that comes back, and a listed limit that is
  caught now (it must then be taken off the list, so the list cannot flatter).
- The good side is held the same way: 13 good pages and 1 good file are told they are bad,
  listed by id; a fourteenth fails the test.

One thing the list shows that the tables above did not: **3 of the 38 pages were flagged by
0.2.0 and are called ok now** (two stale copies and one page of another country, all three
labelled `empty` by a "no results" rule that fired on any short page). The rule was made
narrower because it raised false alarms; these three are its price. They are of kinds that
are stated limits, and the test keeps the number in sight.

## EXTRA 2: speed and memory

| What | Before | After | Held by |
|---|---|---|---|
| Slowest of 9,728 crafted pages (64 and 256 KiB) | 0.29 s | 0.14 s | `tests/guard/test_hostile_input.py`, limit 0.25 s |
| Slowest page of 20 MB (7 kinds) | 0.03 s | 0.03 s | same file |
| 10,000 factory pages in a row, one `Watch` | not measured | 56 s, 1.6 MiB kept | same file (1,000 pages, under 1 KiB each) |
| `scrapewatch check`, CSV of 1,000,000 rows | 175 µs a row (2,000,000 rows: 350 s) | 147 s, 756 MiB (`checks/results/2026-12-23-big-file/`, measured after the reviewer's fixes) | `tests/perf/test_big_inputs.py` |

**The one fault.** A page between 64 and 256 KiB that is all tags or all spaces is read on
(four windows), and then twelve notice patterns each tried every one of its 131,000 tag ends:
0.27 to 0.29 s, over the limit. The first fix, searching only the first 64 KiB of the page's
own markup, was thrown away: it made a "no products found" notice behind 84 KiB of empty
tags come out as `ok`, which is the fault this night is about. The fix that stayed gives
the same answers: a pattern of the shape "tag end, spaces, words" is tried only where text
follows a tag end. That the answers are the same was checked on the 1,025 factory pages
with markup and on 150,000 random texts (0 differences), and the notice behind the tags is
a test.

**Not fixed, and said.** A file costs about 0.15 ms and 0.7 KiB a row, as before.
The time is spread over many small steps (cleaning, pydantic objects, hashes); a fast path
in the URL cleaner was tried and gained nothing measurable, so it was not kept. The memory
is by the row because keys and distinct text values are kept to the end. Both numbers are
now in the README and in docs/architecture.md, and two tests fail when the cost stops
being by the row. A million rows need about two and a half minutes and 0.75 GB.

## EXTRA 3: the release

Version 0.3.0 is prepared and not tagged. `scripts/release_check.py 0.3.0` names what only
the day of the release can fill in: the date in the CHANGELOG heading, the date in
`CITATION.cff`, and the README paragraph "Until 0.3.0 is on PyPI". The check is new for the
citation file: 0.2.0 went out on 17 December with `date-released` of 9 December in it,
because nothing looked. In a copy of the tree `--prepare` left it "ready to tag 0.3.0".

The CHANGELOG of 0.3.0 says in plain words what changed, and has a part "Still open" with
what the version does not catch.

The lines to type, after reading the decisions below (they are also in
docs/publish-checklist.md, section 6):

```bash
git checkout main && git pull --ff-only origin main
git merge --no-ff origin/ok-truth-1223 && git push origin main
uv run python scripts/release_check.py 0.3.0 --prepare "$(date -u +%F)"
git diff
git commit -s -am "release: 0.3.0" && git push origin main
git tag -a v0.3.0 -m "scrapewatch 0.3.0" && git push origin v0.3.0
```

Wait for CI on `main` after each push to it. The tag starts release.yml, whose `publish` job
waits for approval.

## The gate: the checks

On the last commit of the branch, 23 December 2026, after both outside rounds:

- `ruff check .` and `ruff format --check .` clean; `mypy`: no issues in 201 source files.
- The whole suite on Python 3.11, 3.12, 3.13 and 3.14, each in its own environment:
  2,248 passed, 22 skipped (the same 22 as on `main`: live sites, optional packages).
  `main` had 1,560 passed.
- Coverage 95.20%; `main` has 95.11%.
- Wheel and sdist built, `twine check --strict` passed. The tests shipped in the sdist
  pass against the installed wheel in an empty environment (Python 3.13, timing tests
  left out): 2,034 passed, 11 skipped.
- `scripts/release_check.py 0.3.0` names three things, all of them for the day of the
  release: the date in the CHANGELOG, the date in `CITATION.cff`, and the README paragraph
  "Until 0.3.0 is on PyPI".
- `origin/main` is still e2b34ac, the commit this branch started from: there was nothing
  to merge.
- GitHub's own CI (`ci.yml`, job `test`) passed on every push of the branch, the last one
  checked being a9a7c56.
- The factory on the last code, same seed: 38 of 840 bad pages called ok, 13 of 335 good
  pages called bad; 36 of 212 bad files pass, 76 go live; 1 of 30 good files is told off.
- Timing tests have fixed limits and this machine does not have a fixed speed. One
  (`test_record_response_64k_guard_on`, limit 4.5 ms) failed once on Python 3.11 while
  other jobs ran beside it; the cause it pointed at was real and is fixed (decision 40).
  Another (`test_classify_64k_under_budget`, limit 4.5 ms) failed once on Python 3.12 at
  4.6 ms with nothing beside it and passed on the next run: at that hour the same page
  took 3.4 ms on this branch and 3.5 ms on `main`, twice what both took in the afternoon.

## The gate: the fresh reviewer said "Not today"

One reviewer who had seen neither the factory nor the fixes got two hours on ac177a9, with
the wheel he built himself and without a network: one hour to get "ok" for a page or a file
that is not ok, one hour as a new reader who wants to complain. About 150 kinds of bad page,
about 110 bad files and gate situations. His verdict, word for word:

> Not today: a visitor gets `ok` from a refusal in plain words, `pass` from a run in which
> every request failed or was unreadable, and a published file in which every row breaks a
> rule, each within minutes and each against a sentence in the README.

He was right on all three. The second and third were faults and are fixed. The first is a
limit of the method; it is not fixed, and it is now said in the first place a reader looks.
**No second outside reviewer has checked these fixes.** They were made by the one who made
the faults, and they are held by tests written beside them.

| Find | What he showed | What was done |
|---|---|---|
| 1 | A file in which all 400 rows break a field rule is published with a warning. NaN keeps `min` and `max`. Prices times 10, times 60, one price in ten times 100, every URL from another site, a title that is an HTML error page, and the file of four days ago all pass or warn. | More than a fifth of the records breaking a rule holds the run. NaN and infinity are no numbers. The unit check holds a median that moved five times or more, and values ten times outside earlier runs. New keys, markup in a field and an old copy warn. `tests/checks/test_reviewer_files.py` |
| 2 | `watch()` says `pass` for 50 pages of undecoded gzip, 50 API calls that answered 403, 50 timeouts under httpx, 50 redirects to `/captcha` nobody followed, 50 answers without a byte, and for `w.verdict` read inside the block. | `unknown` counts as blocked; a run without documents is judged on all responses; a run that recorded nothing is held; the verdict before the end is a hold; a 3xx is judged by its `Location`; no body is `empty`. httpx timeouts still need `record_error`, and the README's first block now shows it. `tests/guard/test_reviewer_pages.py`, `tests/checks/test_batch_verdict.py` |
| 3 | 42 refusals written in everyday words inside a shop's frame: 41 are `ok`. | **Not fixed.** A list of phrases cannot hold a sentence nobody has written yet. The "one bad page in 800" of docs/guard-rules.md is gone; the README, the CHANGELOG and that page now name this as the largest gap and the data check as the net for it. His 42 notices stay in `tests/guard/test_known_limits.py`, which fails when the 41 moves in either direction. |
| 4 to 8 | A block page under `application/octet-stream` or a header without a value; six JSON refusals without the word "error"; a UTF-8 notice under a wrong charset; the same block page `block` at 60 KiB and `ok` at 70; a status of -1 or 100000; a `bytearray` body raises. | All fixed in `features.py` and the rules (sniffing, JSON shapes, UTF-8 first, the second look, status bounds, bytes-like bodies). `tests/guard/test_reviewer_pages.py` |
| 9 | Walls and cuts: a captcha in a form whose only field is hidden, text in `<noscript>`, a meta refresh after one second, a login wall without a password field, an age gate, a consent wall in its own words, a script redirect, pages and files cut between two elements. | The first three, a JSON list cut after an object and a text body short of its `Content-Length` are fixed. The walls in the site's own words, the script redirect and the cut between elements are limits, listed in docs/guard-rules.md. |
| 10 | The gate: a symlinked live file is replaced by a plain file while the real one stays; a cron job started from another folder finds no history, passes a file with three quarters of its rows gone and publishes it; exit 3 after the file went live when stdout is full. | The link is followed; a file that would replace a published one with no earlier run to compare with is held; the exit code is the verdict's; checking the live file itself is an error. `tests/cli/test_reviewer_gate.py` |
| 11 | `PHPSESSID`, `session_id`, `id_token`, `X-Amz-Signature` and five more are written to the history in plain text, against the README. | The pattern is wider; `token_type=bearer` stays readable. `tests/cli/test_reviewer_gate.py` |
| 12 | Good pages called bad: a cart badge "0 items", `/index.html` at `/`, an address with "signing", `"error": 0.2`, `"status": "failed"` in a record, a book titled "Access Denied", a record titled "Not Found", a side box "No articles found". | The first five are fixed. The last three stay, and are listed as known false alarms. |
| 13 | `$1,299` is "ambiguous" and the feed is unusable, with no word on what to set; `Decimal` from Parquet is "not a number". | The summary says what to write in the rules; `Decimal` is a number. |
| 14 | `rules validate` says "ok" to a misspelled key field and to limits that can never fire. | `note:` lines for both; a field no record has is noted in the run. |
| 15 | Exit codes: `rules validate` 1 for invalid, `guard classify` 0 for a block. | Left as they are (compatibility) and said in the README. |
| 16 | The quick start does not run as written; "use 0.2.0 for pages you do not trust"; "one line, nothing else changes"; "only when it passes"; "four packages"; a million rows quoted from a docstring; a UTF-16 file from PowerShell without a word; errors that name a temporary copy. | Each fixed. The quick start runs as written in a test (`tests/test_readme_quickstart.py`); the million rows are a committed run (`checks/results/2026-12-23-big-file/`). `scrapewatch history --help` no longer promises pruning. Left: `--report` with `--json` prints two summary paths (decision 17). |

What he could not break is in his report and is longer than this table: every status
refusal, the vendor pages, cut bodies with a `Content-Length`, 22 bodies built to be slow
(slowest 121 ms), every broken file format (exit 3, live file kept), two and six checks at
once on one live path, a file swapped under the check, the price cleaner on 84 odd strings.

What a reader will still post, and it is fair: the README's own battle numbers say that
status checks alone catch most of what the guard catches (223 of 344 against 245), that on
2xx problem pages it caught 18.3%, and that the rules of 0.3.0 have not met a real site.
Those numbers are generated from the run of 20 December and were not touched. Only a battle
run with the new rules can change them.

The factory after these fixes, same seed: pages unchanged (38 of 840 bad pages called ok,
13 of 335 good pages called bad). Files: 36 of 212 bad files pass without a word, as
before; 76 go live where 78 did; 1 of 30 good files is warned, none is held.

## The gate: a second outside tester

The fixes of the first review were written in a hurry, so a second tester who had seen
neither the factory nor the first review got them: break the fixes, and find good data they
now hold. He needed twelve minutes. Three fixes did not hold, and seven held good data.
All ten are fixed, each with a test (`tests/guard/test_good_answers_stay_ok.py`,
`tests/checks/test_good_files_stay_good.py`, `tests/cli/test_reviewer_gate.py`).

| | what he got | cause | now |
|---|---|---|---|
| 1 | `pass` and published: one price in ten times 100, in a feed whose prices are JSON numbers | the unit check ran on fields cleaned with `price` only | number fields named for money are checked; hold |
| 2 | `pass` and published: a file with three quarters of its rows gone | the gate held only when the other history was empty; this one knew three old runs | held whenever the history does not know the run that is live |
| 3 | `pass` and published: every row from another site, rules without a `key` | new keys and old copies were judged for rules with a key only | a row is its own key; warn |
| 4 | a run of pages and their images, or of PDFs: hold | `unknown` became a bad label, and every binary body is `unknown` | a binary body under its own content type is `ok` |
| 5 | a stock API whose records carry a message: hold | the JSON refusal shapes matched any small object with a refusal word | the object must hold nothing but the report |
| 6 | a good feed with fifteen new products far above or below the rest: hold | far values counted whoever they belonged to | records new in this run warn at most |
| 7 | a price range in an optional field on 30% of rows: hold on every run | a cleaning flag counted as a broken rule | a flag in a usable record is no broken rule |
| 8 | an id that redirects to `/books/forbidden`: `redirect` | the block words were looked for anywhere in the path | first part of the path only |
| 9 | exit 1 on good feeds: one price back to yesterday's; a field that keeps the page | `batch.old_copy` and `batch.markup` had no lower bound and no way out | 2% must differ; fields named `html` are left out |
| 10 | `;jsessionid=` in the path stored in plain; page tokens hidden | redaction read the query only, and hid every key with "token" in it | both fixed |

Smaller ones, fixed with them: a status board that reloads itself (`redirect`), JSON
documents one after another (`error`), a job record with `"status": "failed"`
(`error_page`), a run of HEAD requests (`empty`, hold; this one was in 0.2.0 too).

Left as it is and written down (CHANGELOG, "Still open"): more than half of the prices at
0.00 under `min: 0` warn and publish; a title that is a piece of an error page is not seen
as markup; a live path that is a hard link to the server's file; a clearance of more than
5% of the known products to under a tenth of the cheapest earlier prices is held as a unit
error; a history that 0.3.0 wrote cannot be read by 0.2.0.

What this round says about the first one: every one of the seven false holds came from a
fix that was tested against the attack and not against ordinary data. The factory has good
pages and good files, and none of them had an image, a JSON record with a message, a new
product line or an optional price range in it, so its numbers did not move: after these
fixes it reads as before (38 of 840 bad pages called ok, 13 of 335 good pages called bad;
36 of 212 bad files pass, 76 go live, 1 of 30 good files is told off). A third tester
would find more of the same kind. That is the honest state: the checks added in this
release have met two testers and no real feed.

The twelve million-row files of the factory were also run at their true size during the
gate (the tables above use 20,000 rows for them): all twelve held, none published, 47 to
297 seconds each.

## Decisions for Siddharth

Every point below was open during the night. Each was decided on the side that holds data
back or changes less, and each can be turned round by you. The first group matters most.

**What "ok" still covers (guard)**

1. An honest 404 or 410 stays `ok`: the page says what it is, and the scraper's own status
   check is the right place for it. A whole-title "page not found" with status 200 is a soft
   404 (`error_page`).
2. A bare empty JSON list (`[]`, or `{"items": []}` without a count of zero beside it) is not
   judged: many good answers are empty. 16 factory pages stay `ok` for this.
3. A stale copy is flagged only when a cache itself says so (a `Warning` header 110 or
   111, `cf-cache-status` or `x-cache-status: stale`, or the banner a cache puts on a kept
   copy). A copy that only carries yesterday's date or a large `Age` is `ok`: 14 factory
   pages. Nothing in one answer tells an old page from a page that did not change.
4. Another country or currency is flagged only when the final URL says so. A page that
   changed its prices without changing its URL is `ok`. 8 factory pages.
5. Three of those 38 pages were flagged by 0.2.0 and are `ok` now: the "no results" rule
   that caught them fired on any short page and was made narrower (it raised false alarms).
6. A page in an encoding nobody declared is read as Latin-1 and judged; when no rule
   matches it is `unknown`, not `ok`.
7. A short forum thread titled with a consent phrase is still called a consent wall, and a
   Playwright app shell (a page that fills itself in by script) is still `empty`; the
   integrations page says what to set.
8. The vendor groups for consent, DataDome, Imperva, F5 and the Cloudflare title were made
   narrower to stop false alarms. Their effect on real sites is unknown until a battle run.

**What the publish gate still lets through (files)**

9. The first three runs of a feed stay `pass` when nothing in the file itself is wrong,
   and say "Not compared with earlier runs". 34 of the 36 bad files that pass without a
   word are first runs. Holding every first run would hold every new user's first file.
10. Your thresholds are as they were: the hold for missing rows starts above 50%
    (`row_count.hold_pct`), so 45% of the rows gone is a warning and the file goes live;
    duplicates only warn (`duplicates_hold_pct` is null). Prices times 100 without rules
    only warn. Future dates need `max_days_ahead` in the rules. 40 bad factory files go
    live with a warning that names the cause; `--hold-on-warn` holds every one of them.
11. New defaults that hold more than 0.2.0 did: `batch.constant` holds; a file over ten
    times its usual size holds (`hold_above_pct` 900); a required field of the wrong type
    makes the record unusable; whole-row duplicates count when the rules have no key; a
    unit error is looked for on every price-cleaned field. `batch.encoding` only warns.
12. Decision D6 is amended: when fewer than three runs passed, runs that ended in pass or
    warn are the baseline. A held run never is.
13. Only fields named in the rules are compared with history (as before; now in the
    README). `keep_values: 0` now really keeps no value (hashes), where the README had
    promised it and history had stored the twenty most common values.

**The command line and Windows**

14. `scrapewatch check` sends no alert; the README says so. Not built.
15. Windows is not in CI. The README says "tested on Linux only so far"; `pyproject.toml`
    still says "OS Independent". The Windows fixes of this night were made by reading the
    code, and are tested on Linux with the Windows conditions set up by hand.
16. `tzdata` is not made a dependency on Windows (D7 stays); the rules error names it.
    An unknown `assume_tz` is now a rules error (exit 3), where each date was flagged.
17. `--report` with `--json` writes two summaries, as designed.

**The audit of 11 December**

18. W-05: the headline keeps counting HTTP 429. W-10: no fifth page role without your yes.
    W-20: `fixes_by_normalizer` stays until 1.0. W-31: no option to write cleaned records.
    W-33: the lock stays resolved for 3.11.5 and later.
19. W-07 and W-25 are done in code and wait for a run: the next run file carries the
    `unseen` part and its revisions. With today's list every site has been read, so an
    unseen rate needs new sites on the list. The labels in the vault are not signed yet.
20. W-29: email addresses in stored URLs are replaced; phone numbers are not, because
    nothing tells one from a product number.

**The release and the numbers**

21. Version 0.3.0 is prepared with the paragraph "Until 0.3.0 is on PyPI". You tag.
22. The rules of 0.3.0 have not been through a battle run, and the README says so. Every
    number in `proof/` is from the rules of 0.2.0. A run before the tag is your choice.
23. The README's 1.1 ms per page is the measurement of 8 December. On one machine the
    rules of 0.3.0 take 11% longer on Python 3.12 and 15% on 3.11 (1.73 against 1.56 ms,
    1.83 against 1.59 ms, guard alone, same machine, same minute); the README says that.
24. A million rows cost about two and a half minutes and 0.75 GB. Not made faster: the time is
    spread over many small steps, and the memory is the keys and the distinct values.
25. The factory's "after" numbers are on pages and files the fixes were made for. Five
    other seeds gave 31 to 39 misses and 8 to 16 false alarms, about the same. The outside
    check is the fresh reviewer at the gate (above), not these numbers.

**After the reviewer (each holds more than before; each can be turned round)**

26. **A refusal in the site's own words is `ok`, and stays so.** Not fixed on purpose: more
    phrases would catch his 42 sentences and not the 43rd, and wide patterns ("access",
    "paused") would raise false alarms on good pages. The docs say it; the data check is
    the net. Whether that is enough for the front page of Hacker News is your call.
27. `unknown` counts as blocked, and is in `BAD_LABELS`. A program that read that set sees
    one more label.
28. A run that recorded nothing is held. A script that opens `watch()` and records only
    later, in another process, now gets a hold from the empty one.
29. `w.verdict` before the end of the block is a hold. A script that read it early and
    published on `pass` now holds: that is the point, and it is a change.
30. More than 20% of records breaking a rule holds the run (`rule_break_hold_pct`). A feed
    whose rules are stricter than its data, and that was published with a warning every
    day, is held from 0.3.0 on. `null` gives the old behaviour.
31. A median that moved five times or more holds (`shift_factor`). A feed that really
    changes its prices fivefold in a day is held once; `shift_factor: null` turns it off.
32. New keys above 90%, an old copy, and a web page in a field only warn. Each can be a
    true state of a feed (a new catalogue, a site that did not change for days).
33. A file that would replace a published one without any earlier run to compare with is
    held. This also holds the honest case "I deleted `.scrapewatch`": the way out is
    `--history` at the old folder, or removing `last-good.json` beside the live file.
34. `--promote-to` at the file that is being checked is an error (exit 3). A symlinked
    live path now changes the file the link points at.
35. No body with status 200 is `empty` only for pages fetched with GET, so a POST or a
    beacon that answers nothing does not raise the blocked share.
36. Exit codes of `guard classify` (0 for any label) and `rules validate` (1 for invalid)
    were left, for compatibility, and are said in the README.
37. The reviewer left one file outside the repository, `/nonexistent-dir/x/run.json` at
    the root of this machine, and was refused its removal. It was left alone.
38. The README's battle block was not touched. Its numbers make the weakest point of the
    project plain (status checks catch most of it). A battle run with the rules of 0.3.0
    before the launch is the one thing that would give the page a number for this version.
39. The reviewer, as a reader: the process files in `docs/` (build progress, plans,
    reviews, this file) and the sponsor line under the quick start read as a work log and
    an advertisement to a first visitor. Nothing was moved or removed; that is yours.
40. A second look at a cut page happens only when a rule matched in all but the amount of
    text. Reading every cut page with little text of its own a second time was tried first
    and cost every page over 64 KiB half as much time again, so it was not kept.
41. A binary download under its own content type is `ok` (with a signal that it was not
    read), not `unknown`. In 0.2.0 it was `unknown`, which did not count then. The other
    way, keeping `unknown` and not counting it, needed a second kind of `unknown` in the
    counts.
42. Which number fields get the unit check when the rules do not say: those cleaned with
    `price`, and those named for money. Every number field would be the wider net, and
    would hold a feed of temperatures or stock levels on an ordinary day.
43. The gate holds whenever the history does not know the published run. This also holds
    the honest case "I rebuilt the history": the way out is the same as in 33.
44. A deep clearance (more than 5% of the known products at under a tenth of the cheapest
    earlier prices) is held as a unit error. From the values alone it cannot be told from
    prices divided by 100; the previous prices are not kept, only their hashes.
45. `ticket` and `pass` as query keys stay hidden, though a support ticket number is no
    secret: a single sign-on ticket and a password are. Page tokens are readable again.
46. Rules without a key now keep one hash a row, in memory and in the history, as rules
    with a key always did. What that costs at a million rows was not measured: the
    million-row measurement in `checks/results/` is a feed with a key.
47. 0.2.0 cannot read a history folder that 0.3.0 wrote to (it holds every run). The
    CHANGELOG says so. Making 0.3.0 write what 0.2.0 accepts would mean dropping the new
    count from the stored summary.
