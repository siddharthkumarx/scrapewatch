# Changelog

All notable changes are recorded here. The format follows Keep a Changelog; versions follow
the policy in docs/architecture.md section 17 (until 1.0, a minor version may change the API,
always with an entry here).

## 0.3.0 (unreleased)

The pages and files that got "ok" though they were not. A factory of made-up answers with a
known truth (`tests/factory/`) was built to find them, and then a reviewer who had seen
neither the factory nor the fixes spent two hours getting "ok" for bad pages and bad files.
The fixes for both are below, and what is still open is at the end. The first battle run with
these rules is that of 27 December 2026 ([proof/](proof/)). The date is set when the tag is
pushed (`scripts/release_check.py`).

### Changed

- Guard `rules_version` 2026.12.5, 55 rules (40 before). A refusal is now a refusal whatever
  status carries it: the content rules apply to every status but an honest 404 or 410, and
  status rules name classes, so any 5xx, any 4xx but 404 and 410, and a status outside 100 to
  599 are `error_page`. Pages that 0.2.0 called `ok` and 0.3.0 does not:
  - a block, challenge, captcha, rate-limit, sign-in, maintenance or not-found notice with
    status 200 or 202 inside the site's own frame, when its title or first heading says what
    it is (in ten languages) and the page holds under 500 characters of text of its own;
  - a JSON answer with status 200 that reports an error (`block`, `rate_limit`, `login` or
    `error_page` by its words), or whose row list is empty beside a count of zero (`empty`);
  - a body that stops before its end (`error`);
  - the site's front page in answer to a deeper URL, and a final URL that names another
    country, language or currency than the request did (`redirect`);
  - a copy that a cache marks as stale (`error_page`);
  - a consent wall in any language, an empty listing in ten, a captcha gate inside a frame.
- Fewer false alarms from the guard: a captcha widget in a form that has a field to fill in
  no longer makes a short page a `captcha`; a short page with a cookie bar is no `consent`
  wall (the banner text counts on pages under 300 characters, 1,500 before); Imperva's script
  on a short page with text is no `challenge` (the page must hold under 40 characters, 1,000
  before); the F5 sentence and the rate-limit words count only on a page with under 500
  characters of text of its own; `0 items` in a table cell is no empty listing; the DataDome
  host name alone counts only on a page with under 200 characters of text (1,500 before);
  on a Cloudflare server only the stock title "Just a moment..." in full counts, not a
  title that starts with the words.
- The guard reads on, once, up to four windows (256 KiB), when the first 64 KiB of a longer
  body hold under 200 characters of visible text.
- A body in an encoding nobody declares, neither UTF-8 nor cp1252, is no longer left unread:
  its markup, markers and amount of text are judged, and a refusal among them gets its
  label. A page that matches no rule keeps the label `unknown`.
- A cut-off body gets the label `error`, which until now only a failed request had.
- Files that 0.2.0 published and 0.3.0 holds or warns about:
  - A feed that warns on every run (two empty titles a day) had no baseline, so nothing was
    ever compared with its history. When fewer than three runs passed, the runs that ended
    in pass or warn are now the baseline, and the run says so. A held run is never part of
    one. This amends decision D6.
  - A record whose required field holds a value that is not of its type ("N/A" for a price)
    is not usable. A file in which every price is "N/A" was published with a warning; it is
    held now, as a file without the prices always was.
  - A file more than ten times its usual size is held (`batch.row_count.hold_above_pct`,
    900 by default; `null` keeps it a warning).
  - A field cleaned with `price` is checked for a unit error (times 100, times 1,000)
    without being named under `batch.unit_error.fields`. `fields: []` turns the check off.
  - Rules without a `key` compare whole rows: a row that repeats an earlier one is a
    duplicate, is not usable, and counts for `batch.duplicates`.
- Fewer false alarms on files: a column that is new on every run (a scrape date) is no
  longer "values never seen before", and a clock or counter is no shifted distribution.
  Every feed with a date column warned on every run once it had a baseline.
- Numbers a file keeps as text (every number in a CSV) have numeric statistics, so a CSV
  without `clean` rules gets the distribution check. The records keep their text.
- A CSV whose header has no comma but semicolons, tabs or bars is split at those, and `.tsv`
  is read as CSV. UTF-16 text without a byte order mark is an error (exit 3), not a file of
  oddly named columns.

- The command line, as a new user met it:
  - On a console that is not UTF-8 (cp437, cp1252, `LANG=C`) the summary of a held run
    crashed while it was printed and the command ended with exit code 1, which means
    "warn". What the console cannot show is now printed escaped, and the exit code is the
    verdict's. Any other fault inside scrapewatch ends with exit 3, never 1.
  - `scrapewatch guard classify` on a saved response: a byte order mark before `HTTP/`
    made a saved 403 a page with status 200; of several header blocks (`curl -i -L`) the
    first was read, now the last. The command prints the status it judged and where it
    came from.
  - A run that was compared with no earlier run says so under "All checks passed". The
    `findings:` line counts the run's own findings too (it said "hold 0" above a batch
    finding that held the run). The `fixes:` line says that the file is not changed.
  - `scrapewatch` without a command prints the help and exits 0 (3 before). `check` takes
    its rules from `rules:` in `scrapewatch.yml` when `--rules` is not given. Every option
    has a help text. `init --dir` names the file it wrote.
  - Rules, settings and JSON Schema files that are not UTF-8 are an error with a sentence
    (exit 3), not a traceback. One JSON object written over several lines gets a message
    that says what is read. A time zone name in `assume_tz` that Python does not know
    (every name on Windows without the `tzdata` package) is an error in the rules; each
    date was flagged one by one before.
- With `keep_values: 0` no text value of a record is kept any more: history stored a
  field's twenty most common values whatever the setting said. It stores a hash of each
  now, the comparison with earlier runs works on the hashes, and batch findings name no
  value.
- No crafted page takes the guard longer than 0.25 s. A page of 256 KiB of tags with nothing
  between them took 0.29 s, because a dozen notice patterns each tried every tag end; on a
  long page they are now tried only where text follows a tag end, which finds the same
  matches (slowest crafted page now: 0.14 s).
- An email address in a stored URL (path, query or fragment, with `@` or `%40`) is replaced
  by `[email]`. `redact_url(url, emails=False)` keeps it, as the key of the
  conditional-request cache does.
- The publish gate tries a replace again for a second on Windows, where a file that another
  program has open cannot be replaced; a run id with a path separator or `..` is refused;
  a run named like a Windows device (`con`, `nul`) gets a report directory with `_` before
  the name.

- After the outside review, runs: what `pass` meant where it should not have.
  - **A run in which no page could be read is held.** `unknown` (a body the guard could not
    decode, such as gzip nobody unpacked) now counts as a bad label: it is in `BAD_LABELS`
    and in the blocked share. Fifty such pages passed.
  - **A run without a single document is judged on all its responses.** Fifty API calls
    that all answered 403 passed, because the blocked share counted documents only.
  - **A run that recorded nothing is held**: no response, no error and no record, in a run
    without data rules. (With data rules it always was: "0 usable records".)
  - **`w.verdict` inside the `with` block is a hold** that says the run has not finished.
    It was an empty verdict whose status read `pass`, so a script that asked too early
    published on it.
- After the outside review, files: what was published and is held or warned about now.
  - **More than a fifth of the records break a rule: hold** (`verdict.rule_break_hold_pct`,
    20; `null` turns it off). Field rules warn, and a warning publishes, so a file in which
    every price was above its `max` went live. A few bad records warn as before.
    `counts.rule_breaking_records` is new in the JSON summary.
  - **NaN and infinity are not numbers.** A file whose every price was NaN kept
    `type: number, min: 0, max: 1000`. A price of 1e308 in every row crashed the check
    (exit 3); a `Decimal` from a Parquet file was refused as "not a number". All three are
    read rightly now.
  - **Prices in another unit, scale or currency.** The unit check knew times 100 and times
    1,000. A median that moved five times or more either way is now held whatever the
    number (`batch.unit_error.shift_factor`), and so is a file in which more than 5% of the
    values lie ten times outside what earlier runs held, such as one price in ten times
    100, which leaves the median where it was (`outlier_factor`, `outlier_warn_pct`,
    `outlier_hold_pct`).
  - **Records that are not the feed's.** When more than 90% of the keys were not in the
    previous run, the run warns (`batch.new_keys`; `batch.changed_share.new_keys_warn_pct`
    and `new_keys_hold_pct`). Not for a feed whose keys are new on every run.
  - **A web page where a value belongs** (a title that is an HTML error page) in more than
    1% of the records warns (`batch.markup`, `batch.markup_warn_pct`).
  - **An old copy.** A file that equals, record for record, an earlier run that is not the
    last one warns (`batch.old_copy`).
- After the outside review, the publish gate (`scrapewatch check --promote-to`):
  - A live path that is a symbolic link stays one, and the file it points at is replaced.
    The link was replaced by a plain file, "promoted" was printed, and the file a web
    server read never changed.
  - Checking the live file itself (`check live.jsonl --promote-to live.jsonl`) is an error,
    exit 3: nothing is held back that way.
  - A file that would replace a published one without being compared with any earlier run
    is held (`batch.history_elsewhere`). The history folder is `.scrapewatch` in the folder
    the command starts in; a job started from another folder found no earlier run, passed
    a file with three quarters of its rows gone, and published it. The summary now names
    the folder it looked in.
  - When the summary cannot be printed (a full disk under a redirected stdout, a closed
    pipe), the exit code is the verdict's. It was 3, after the file had gone live.
  - A read error names the file you gave, not the temporary copy that was checked.
- After the outside review, the guard (`rules_version` stays 2026.12.5, not yet released):
  - A 3xx that nobody followed is judged by its `Location`. A client that does not follow
    redirects got every page as a 302 to `/captcha`, each one `ok`. New rule
    `generic.redirect.block`, also for a final URL at `/captcha`, `/blocked.html` and the
    like.
  - Status 200 and no byte of body is `empty` (new rule `generic.empty.no_body`); in a run,
    for pages fetched with GET.
  - A body that opens like an HTML document is read as one whatever its content type says
    (`application/octet-stream`, a header without a value). A `bytearray` or `memoryview`
    body is read; it raised.
  - JSON that refuses without the word "error" (`{"message": "Forbidden"}`,
    `{"detail": "Request was throttled."}`, `{"success": 0, ...}`, a `captcha` key, GraphQL
    errors with empty data, an error report longer than the window, a list cut after one of
    its objects). `"error": 0.2` and `"status": "failed"` in a record are data, not errors.
  - A cut page that is called `ok` while a rule matched in everything but the amount of
    text is read once more, four windows long: the same block page was `block` with 60 KiB
    of script behind it and `ok` with 70 KiB.
  - A UTF-8 notice under a wrong `charset` header, a captcha in a form whose only field is
    hidden, text inside `<noscript>`, a meta refresh with a delay of up to five seconds or
    without `url=`, a bare block page of up to 2,500 characters, the plain-text line
    `error code: 1020`, and a status below 0 or above 99,999 are no longer `ok`.
  - Three false alarms less: a cart badge (`mini-cart`) outside the header, `/index.html`
    answered at `/`, and a product address that holds "signing".
- After a second outside test, of those fixes. He looked for good data they held and for
  fixes that did not hold, and found both.
  - **A binary download is not an unreadable page.** An image, a PDF or an archive under
    its own content type is `ok`, with the signal "binary body under its own content type:
    not read". It was `unknown`, which counts against a run since this release, so a run
    that fetched pages and their images was held. Bytes under a text type (HTML, JSON,
    plain text) or under none are `unknown`, and a refusal page sent as
    `application/octet-stream` is still read.
  - **JSON that says something about its own record is data.**
    `{"sku": "A-1", "in_stock": false, "message": "Currently unavailable"}` was
    `error_page`. The refusal shapes above now need an object that holds nothing but the
    report: a message, a code, a request id. `{"captcha_provider": "recaptcha"}` describes
    a setting, `{"success": 0, "skipped": 12, ...}` counts imports, and
    `{"job_id": 17, "status": "failed"}` is a record about a job. JSON documents one after
    another (`{"a":1}{"a":2}`) are whole, not cut.
  - `generic.redirect.block` reads the first part of the path, after a language or a
    service folder at most. `/books/forbidden` and `/wiki/captcha` are pages about the
    word, and an id that redirects to such a slug is no redirect to a block page.
  - A meta refresh is a redirect only on a page with under 500 characters to read: a status
    board that reloads itself every five seconds and names its own URL is a page.
  - The answer to a HEAD request is never `empty` in a run.
  - **Prices that come as numbers are checked for a unit error.** Without
    `batch.unit_error.fields`, the check ran on fields cleaned with `price` only, and a
    price that is a JSON number needs no cleaner: every price times 60 warned, one in ten
    times 100 passed. Number fields whose name says money (`price`, `sale_price`, `cost`,
    `amount`, `fee`) are checked too. Other number fields are named by hand, and
    `scrapewatch rules validate` says so when none is checked.
  - **A new line of products is no unit error.** Far values warn above 1% as before; for a
    hold (above 5%) only the records the previous run had count, when the rules name a
    key. Fifteen new products priced far above the rest held a good feed.
  - **A value the cleaner would not guess at is a flag, not a broken rule.** A price range
    in an optional field on 30% of the rows held a feed on every run. Such a record no
    longer counts in `rule_breaking_records`; in a required field it does, as the record is
    not usable.
  - **Rules without a key compare whole rows from run to run.** `batch.new_keys` and
    `batch.old_copy` did nothing for them, and a file in which every row came from another
    site passed without a word. A row is its own key now (one more hash a row in the
    history), and the check runs when the last two runs shared half of their rows or more.
  - `batch.old_copy` needs more than 2% of the records to differ from the last run
    (`batch.old_copy_min_pct`; `null` turns it off): one price that went up for a day and
    came back gave a file equal to the one before last.
  - `batch.markup` leaves out a field named for the page it keeps (`html`, `body_html`,
    `raw`, `page_source`), and sees a value that starts with `<title`.
  - **The gate holds whenever the history does not know the run that is live**
    (`batch.history_elsewhere`), also when that history holds other runs of the name. A
    job that had run from another folder months before, on a quarter of the catalogue,
    passed a file with three quarters of its rows gone and published it.
- More secrets are kept out of stored URLs. A query key was secret only by its full name
  (`token`, `session`); now `session_id`, `PHPSESSID`, `jsessionid`, `id_token`,
  `refresh_token`, `client_secret`, `csrf_token`, `jwt`, `subscription-key`, `app_key`,
  `authorization`, `passphrase`, `auth_code`, `code_verifier` and the `X-Amz-` keys of a
  signed download link are too, in the URL and in a stored `Location` header, and so is a
  session in the path (`/list;jsessionid=...`). A page token (`pageToken`,
  `next_page_token`, `continuation_token`) and `max_tokens` stay readable: they are no
  secrets, and with them hidden every page of a list read the same in the history.
- A history folder that 0.3.0 has written to is not for 0.2.0 any more: the run summary has
  a new count, which 0.2.0 refuses, so `scrapewatch check` of 0.2.0 holds every run there
  ("history is not usable"). Going back to 0.2.0 means a new history folder.

### Added

- `scrapewatch rules validate` prints `note:` lines for rules that are valid and check
  nothing: a name under `key`, `unit_error.fields`, `changed_share.ignore` or `currency`
  that is no field (a misspelling), and a row-count limit of 100% or more. The exit code
  stays 0. A run notes a field the rules name that no record has (`batch.field_absent`,
  info), and the summary shows it.
- The summary of `scrapewatch check` says what to write in the rules for the two findings
  a first run most often ends on: a price like `1,000` (`clean_options: {locale: us}`) and
  numbers in a CSV (`clean: [number]`). A UTF-16 file (what `>` writes in Windows
  PowerShell 5) is named as one.
- Rule signal `empty_body`; `scrapewatch.guard.classify.classify_body()`;
  `classify_features(..., waiting=)`; `check(..., published_run=)`; `check_records(..., notes=, late=)`;
  `scrapewatch.checks.rules.rule_notes()`; `HistoryStore.value_hash_count()` and
  `value_hashes_of()`.
- `python -m scrapewatch` runs the command line.
- Batch checks `batch.constant` (a field that had five or more different values and has one:
  hold), `batch.numeric_share` (a number field that turned into text) and `batch.encoding`
  (text read in the wrong encoding, in any field, without a rule: warn).
- Field rules `max_days_ahead` and `max_age_days` for `date` and `datetime` fields
  (`field.date`).
- `batch.changed_share.ignore`: fields the share of changed records leaves out. A scrape
  time makes every record count as changed; the warning now names the fields that look like
  one.

- Rule signals `status_between`, `status_not`, `headline`, `main_text_below`, `main_regex`,
  `captcha_guards_form`, `consent_only`, `json_error_regex`, `json_empty`, `cut_off`
  and `locale_changed` (docs/architecture.md section 6.2). Rule files written for 0.2.0 load
  unchanged.
- `scrapewatch guard features` prints seven more keys: `heading`, `main_text_length`,
  `captcha_guards_form`, `consent_only`, `json_error`, `json_empty` and `cut_off`.
  Fixtures without them still load.
- Stored response events keep three more headers when a response has them: `age`, `warning`
  and `x-cache-status`.
- `extract_features()` takes `read_on=` and `own_text=`; `scrapewatch.guard.features` has
  `measure_own_text()`.
- `tests/factory/`: made-up web answers and files with a known truth, every pair of their
  properties at least once, a fixed seed, no network (`python -m tests.factory`). A fixed
  part runs with the normal tests and lists by id every case that got "ok" though it was
  bad, the fixed ones and the ones still open (`tests/factory/known.json`).
- `scripts/release_check.py` also checks that `CITATION.cff` names the version and the day
  of the release, and `--prepare` writes the day. 0.2.0 went out with the date of 0.1.0.

- Battle (no run was made; the published numbers are as they were): a rule in code for
  which pages count as unseen (`battle/unseen.py`), written into every run file from the
  next run on; a run file says how often and with which label set it was computed; the
  review queue no longer shows the guard's label; the public disagreements issue shows no
  group of fewer than five pages; the README states the sites the Terms screen left out
  beside the rates; `proof/README.md` gives intervals where it said "at most".

### Still open

What 0.3.0 does not catch, so nobody has to find it out.

Pages. The largest gap: **a refusal in the site's own words inside the site's own frame is
`ok`.** The rules know the stock sentences of servers, firewalls and shop software; the
outside reviewer wrote 42 notices in everyday words ("Your access has been paused",
"Members only") and got `ok` for 41. The net for those is the data check: such a page has
no records. Also `ok`: a login wall without a password field, an age gate or a consent wall
in words of the site's own; a page that redirects with a script; a body cut between two
elements with no `Content-Length`; an empty JSON list without a count of zero; a stale copy
that no cache header marks; a page of another country when the URL does not say so; a
redirect to another site.

Files. `pass` means the rules were kept and the run looks like the runs before it. Rows that
fall by under 20% pass, and a fall of 20% to 50% warns and is published unless
`--hold-on-warn` is set. On the first three runs nothing is compared with earlier runs (the
run says so). Records that are all new, an old copy, a web page in a field and values
shifted between rows are warnings, not holds. A wrong value that keeps every rule and lies
inside the range of earlier runs is not seen. More than half of the prices at 0.00 under
`min: 0` warn and are published. A number field that is no price by its name is not checked
for a unit error until the rules name it. A title that is a piece of an error page
(`<h1>403 Forbidden</h1>`) and not a whole one is not seen as markup. A live path that is a
hard link to the file a web server reads gets a new file, and the server keeps the old one.
More than 5% of the known products at under a tenth of the cheapest earlier prices is held
as a unit error, also when it is a clearance (`batch.unit_error.outlier_hold_pct: null`
makes it a warning).

A file costs about 0.15 ms and 0.7 KiB of memory a row
(`checks/results/2026-12-23-big-file/`). docs/guard-rules.md has the full
list for pages, with the good pages that are called bad.

### Security

- Every GitHub Action is pinned to a commit instead of a movable tag, and the release job no
  longer runs a third-party action or a cache while it may write to the repository.
- The battle test's vault key is not on the machine while outside pages are loaded.
- Monthly Dependabot proposals, each at least 7 days old.

## 0.2.0 (2026-12-17)

The battle test on 1,000 public sites, the guard rules it led to, and the fixes from the
independent audit of 11 December 2026. Python 3.11 to 3.14. The date is set when the tag is
pushed (`scripts/release_check.py`).

### Removed

- Python 3.10, which reached its end of life in October 2026: `requires-python` is now
  `>=3.11`, and the test matrix runs on 3.11, 3.12, 3.13 and 3.14 (3.14 is new). The
  remaining dependency alerts were on the 3.10 lane of the lock file.

### Added

- Battle test (docs/battle.md): a weekly GitHub Actions run reads three public pages on each
  site of the battle's site list (practice sites, Shopify, WooCommerce, BigCommerce and Magento stores,
  job boards, open-data portals, documentation sites, blogs), twice per page (scrapewatch on
  plain httpx and a plain browser), decides from the pair what each page was and scores the
  guard's label against it. robots.txt is checked for every URL, one request every 2 seconds
  per host, sites whose Terms name automated access are skipped, and no page body is stored.
  Results go through scrapewatch's own publish gate; the aggregates are committed under
  `proof/runs/` and the README quotes the newest run.
- Battle, second round: about 1,000 sites in five tiers (practice sites made for testing scrapers,
  store platforms, JavaScript-heavy sites, public data sources and publishers, sites behind
  a bot defence), recognised by the survey from each home page. Every site also reads a
  path that does not exist (the soft-404 page); the cap rises from six to eight reads per
  site (four pages, two reads each), so the home page, listing, soft-404 page and page past
  the end all fit. The truth table recognises captcha widgets, bot-check scripts and app shells from the
  browser read, and every published rate carries its 95% Wilson interval.
- Battle data is private per site: the site list, candidates, labels, per-site results and
  the review queue live in a private vault repository that the workflow reads and writes
  over SSH with a deploy key, and the run fails closed without it. This repository keeps
  aggregates only (`proof/runs/`, `proof/`, the README section); logs print counts, no job
  uploads an artifact, and `tests/test_no_site_names.py` fails when a public file names a
  site that is not a practice site. The earlier per-site files left the tree, and the benchmark's three stores are named
  `shopify-store-a.invalid` to `shopify-store-c.invalid` in public files.
- `proof/`: one row per battle run (README table, `history.csv`, an animated trend picture),
  written by `scripts/visuals/proof.py` from the committed runs, never by hand.
- The battle records the Actions minutes of every run in `metrics.json` (`battle/actions.py`)
  and reads in 20 shards, each job under 30 minutes.
- Guard rules `generic.empty.no_results` (stock empty-state sentences of WooCommerce, Magento
  and BigCommerce, and "No products found" or "0 items" on pages with little text) and
  `generic.redirect.meta_refresh` (a small page whose only job is an immediate meta refresh).
- Battle configured mode: beside the guard's own numbers, `metrics.json` scores the mode a
  user runs who gives the listing's expected item count (from the browser's read of the
  first listing page), as `configured`, with its own rates and intervals. The unconfigured
  numbers stay the headline.
- `python -m battle.metrics --rescore` scores a stored run with the current rules and truth
  table without reading a page again, and writes it beside the run (vault) and to
  `proof/rescored/`; the README, docs/battle.md and proof/ show it as a re-scored stored
  run beside the published one.
- `battle.splits` and `proof/splits/`: for every run, the guard beside a five-line check that
  reads the status code alone (2xx is fine, 401 login, 404 and 410 error page, 429 rate limit,
  5xx error page, any other code a block), the problems split by 2xx and other statuses, the
  share of 429 responses and the catch rate without them, how often the guard's label is the
  exact family of the truth, and the false alarms on fine and on not-found pages apart.
  `python -m battle.metrics` writes the file for each new run; the README and docs/battle.md
  quote it.
- Guard rule `f5.block`: the F5 BIG-IP page "The requested URL was rejected" with little
  visible text, at 200, 202, 403, 406, 429 or 503.
- `python -m battle.leaks --history` scans every blob, path and commit message the history
  can reach for a battle site name (counts and masked names only), and `--replacements FILE`
  writes the `git filter-repo --replace-text` lines for them outside the repository.
  docs/maintainers-leak-cleanup.md is the owner's plan for the history.
- `scripts/release_check.py VERSION`: the tree is ready to tag when the version, a dated
  CHANGELOG heading and a README without pre-release notes agree; `--prepare DATE` makes it
  so. release.yml runs the check on the tag.

### Changed

- Guard `rules_version` 2026.12.0. `generic.error_page.soft_404` counts 404 in a title only
  as an error code, never as part of a name; `generic.rate_limit.text` no longer labels
  an honest 404 page that mentions rate limits. Both were false alarms in the first battle
  run.
- Guard `rules_version` 2026.12.1, from the battle run of 9 December 2026. The captcha
  widget rules (`hcaptcha.captcha`, `recaptcha.captcha`, `turnstile.captcha`),
  `imperva.challenge` and `generic.consent.wall` no longer fire on an honest 404 or 410: a
  site's own not-found page may carry a contact form with a widget, the bot defence's script
  or the cookie banner (eight false alarms in that run). New rule
  `generic.challenge.client_challenge` labels the small 'Client Challenge' interstitial, and
  `generic.error_page.title` also labels a page whose title is nothing but 'Server Error'.
- Guard `rules_version` 2026.12.2, from the misses of the battle run of 9 December 2026 (the
  second run that day). New rule `generic.empty.app_shell` labels `empty` a 200 HTML page
  the guard read whole that has fewer than 20 characters of visible text and no captcha
  widget: an app shell that only scripts fill in, which a plain HTTP read cannot scrape.
- Battle truth table: a path that does not exist and answers 404 is `not_found` even when a
  script then sends the browser on, and an empty 202 that the browser gets past is a
  `challenge`. `python -m battle.metrics --redecide` scores a stored run again with the
  current table, so a run before the change and one after it are compared on the same terms.
- Battle truth table, from the same run: a page past the end that repeats the first listing
  page (same items, same text, in both reads) is `ok`; a captcha or challenge that only the
  browser met does not decide a home or listing page whose plain read got the full page
  (that page is `ok`); and another 4xx that both reads show as a not-found page is
  `not_found`, even with a bot defence's script on it.
- Guard `rules_version` 2026.12.3, from the 11 December audit: the Cloudflare challenge and
  Turnstile, Akamai, DataDome, HUMAN and Imperva groups also fire at HTTP 200 and 202 when the
  vendor's own page signature meets little visible text, as on the audit's pages; a long page
  that only mentions a vendor, or a 404 or 410, stays as it was. These groups were written
  with the audit's pages in view, so their tests show only that the groups catch the pages
  they were written for; re-scoring the four stored battle runs with them changes 0 of 6,940
  stored reads.
- Guard `rules_version` 2026.12.4, from the same audit. New rules `generic.error_page.4xx`
  (any client error status no other rule explains; 404 and 410 stay `ok`) and
  `generic.block.status` (451 and 999); `generic.error_page.5xx` takes every 5xx, the CDN
  origin errors 520 to 530 among them. Before, a run of nothing but 400, 451 and 520 answers
  passed; it is held now, as their share counts as pages without data. Final-URL rules
  (`generic.redirect.*`) need a change of host, port, path (a trailing slash aside) or query
  and a keyword the requested URL did not have, so an https upgrade of a page whose path holds
  `login` or `consent` is no redirect. `generic.error_page.soft_404` needs the error as a whole
  part of the title on a page with 1,500 characters of text or more ("How to fix error 404 in
  nginx" is an article), and the generic sentence of `generic.empty.no_results` must name what
  a listing holds or be the whole element text ("No evidence found of wrongdoing" is prose).
  Made with the audit's cases in view; re-scored on the stored runs, no scored page changes
  its outcome, and three reads per run cannot be re-scored (docs/battle.md).
- README: the headline says what the battle shows (the guard labels refusals and names the
  vendor, and is strong where the refusal carries an error status) instead of "catches block
  and captcha pages that look like success": in the run of 9 December, 19 of 119 problem
  pages that answered 2xx were caught. The battle section shows the status-only check beside
  the guard, the 429 share, the exact-label agreement and the false alarms on fine pages
  apart, and says that the newest rates partly measure the pages the rules were fixed on,
  until the next weekly run. The install section says which version each claim is about.
- docs/battle.md calls the browser read another engine from the same runner, not an
  independent one, and the five tiers strata (kinds of site, not levels of difficulty). The
  README says that a refusal counts with any refusal label, and which URL parts are redacted
  (an email address or phone number in a URL is stored).
- `release.yml` sets permissions per job: only the publish job can ask for a PyPI token.
- docs/audit-followup.md lists every finding of the 11 December audit with what was done and
  what is left.
- Guard fixtures taken from battle pages carry made-up values and titles: no tracked file
  names a battle site or holds a per-site value.

### Fixed

- Alerts: when a channel answers with an HTTP error, the error's response is closed at once
  instead of being left for garbage collection (seen as a ResourceWarning on Python 3.14).
- The guard decodes a page whose charset is declared only in a `<meta>` tag (looked for in
  the first 4 KiB, after the Content-Type header's): such a page in a legacy charset was
  labelled `unknown` as undecodable.
- The guard's `text_length_below` and `text_density_below` signals no longer match a page
  whose window could not be decoded: its text was never measured, so a count of zero is no
  evidence of a short page.
- The guard accepts only page encodings from a charset (an allow-list of about 45 codecs and the
  WHATWG labels for them). A charset naming a codec that is not a text encoding (`rot13`,
  `base64`, `zlib`, `uu`, `hex` and the like) made the guard raise and the response kept the
  label `ok`; such a charset is now ignored and the body read as UTF-8 or cp1252.
- A response the guard fails on for any reason is labelled `unknown` with the signal
  `guard failed: <error>`, never left `ok`.
- `scrapewatch check --promote-to` checks a copy of the file and publishes that copy. Rows a
  writer added after the check began were published unchecked.
- A record without one of its required fields is not usable, whatever the field's severity:
  a file in which no record has its title and price counted every record usable, was not held
  on a first run and was published. Such a file now has no usable records and is held
  (`min_usable_records`); the cost per usable record leaves those records out.
- A 64 KiB page built to make the guard's title, comment and script, tag or password patterns
  backtrack cost 2.2 to 4.6 s of CPU in 0.1.0. The patterns are bounded now: the slowest such
  page measured 6.2 ms, and `tests/guard/test_hostile_input.py` holds each under 0.25 s.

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
