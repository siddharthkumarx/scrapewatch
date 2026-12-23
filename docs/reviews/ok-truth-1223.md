# ok-truth-1223: when does scrapewatch say "ok" to something that is not ok?

**Continue here:** Stages A to D and EXTRA 1 to 3 done. Next: the gate (four Pythons, then
the fresh reviewer and his finds), then the finish (merge main, gate again, DONE commit).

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
15 ms (148 KB).

## Stage C: files, after the fixes

What changed is in the CHANGELOG under 0.3.0 and in `docs/architecture.md` sections 8 and
12.3; one small feed per cause is in `tests/checks/test_ok_though_bad_files.py`.

**Said ok though bad (verdict pass): 48 of 212 before, 36 after. Went live (pass or warn): 115
before, 78 after. Good files that were warned though nothing was wrong: 10 of 30 before, 1
after.** Same seed, same files, `uv run python -m tests.factory --files --big 20000`. The
"full" rules of the factory gained two lines that 0.2.0 could not read, as a careful user
would add them after the upgrade: `max_days_ahead: 1` on the scrape date and
`ignore: [scraped_at]` under `batch.changed_share`.

Bad files: 212. Said ok though bad (verdict pass): 36. Went live: 78.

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
| duplicates | 31 | 0 | 21 | 10 | 21 | 19 |
| empty_column | 37 | 6 | 6 | 25 | 12 | 19 |
| encoding_broke | 36 | 0 | 8 | 28 | 8 | 18 |
| future_dates | 34 | 10 | 12 | 12 | 22 | 12 |
| half_rows | 31 | 9 | 8 | 14 | 17 | 13 |
| million_rows | 12 | 0 | 0 | 12 | 0 | 11 |
| no_row | 6 | 0 | 0 | 6 | 0 | 3 |
| one_row | 25 | 5 | 1 | 19 | 6 | 11 |
| price_x100 | 35 | 6 | 3 | 26 | 9 | 14 |
| renamed | 37 | 4 | 0 | 33 | 4 | 18 |
| yesterday_rows | 36 | 10 | 10 | 16 | 20 | 13 |

| history | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| first | 70 | 34 | 12 | 24 | 46 | 8 |
| flawed | 65 | 0 | 18 | 47 | 18 | 48 |
| steady | 77 | 2 | 12 | 63 | 14 | 47 |

| rules | files | said ok though bad (pass) | warn | held | went live | cause named |
|---|---|---|---|---|---|---|
| full | 76 | 4 | 13 | 59 | 17 | 57 |
| none | 66 | 24 | 12 | 30 | 36 | 16 |
| quickstart | 70 | 8 | 17 | 45 | 25 | 30 |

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
EXTRA 2): 6.0 s (file-bad-0052, 40,000 rows read).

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
- **Went live with a warning that names the cause** (42 files): duplicates (a warning by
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
- Files: the 115 bad files that 0.2.0 published and the 30 good files. 37 of the 115 must
  stay held; the 78 that still go live are listed (42 with a warning, 36 without a word,
  34 of those on a first run).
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
| `scrapewatch check`, CSV of 1,000,000 rows | 175 µs a row (2,000,000 rows: 350 s) | 155 to 200 s, 673 MiB | `tests/perf/test_big_inputs.py` |

**The one fault.** A page between 64 and 256 KiB that is all tags or all spaces is read on
(four windows), and then twelve notice patterns each tried every one of its 131,000 tag ends:
0.27 to 0.29 s, over the limit. The first fix, searching only the first 64 KiB of the page's
own markup, was thrown away: it made a "no products found" notice behind 84 KiB of empty
tags come out as `ok`, which is the fault this night is about. The fix that stayed gives
the same answers: a pattern of the shape "tag end, spaces, words" is tried only where text
follows a tag end. That the answers are the same was checked on the 1,025 factory pages
with markup and on 150,000 random texts (0 differences), and the notice behind the tags is
a test.

**Not fixed, and said.** A file costs about 0.15 to 0.2 ms and 0.65 KiB a row, as before.
The time is spread over many small steps (cleaning, pydantic objects, hashes); a fast path
in the URL cleaner was tried and gained nothing measurable, so it was not kept. The memory
is by the row because keys and distinct text values are kept to the end. Both numbers are
now in the README and in docs/architecture.md, and two tests fail when the cost stops
being by the row. A million rows need about three minutes and 0.7 GB.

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

## Decisions for Siddharth

(to be filled in)
