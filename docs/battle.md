# Battle test: scrapewatch on real public sites

Every week a GitHub Actions workflow reads the public sites of the battle's site list (293
when it was first built on 2026-12-08; rebuilt in five tiers for the second
battle, see "The site list") twice per page, once with scrapewatch on plain httpx and once
with a plain browser, decides from the pair what each page really was, and scores
scrapewatch's label against it. Each run's aggregate numbers are committed as
`proof/runs/battle-<date>.json`; the README quotes the latest published run and
[proof/](../proof/) lists every run with 95% intervals. Everything per site stays private
(see "Public and private").

## The rules (never bent)

- Detection only. No bypass, no stealth or fingerprint changes, no CAPTCHA solving, no proxy
  or IP rotation. A refused page ends that site for the run: no further pages, no repeat.
- robots.txt is read for every URL, for the agent `scrapewatch-battle` (RFC 9309: a missing
  file allows all; a 5xx, 401 or 403 answer, or none, allows nothing).
- At most one request every 2 seconds per host, at most 8 page reads per site per run (four
  pages, two reads each; `battle/sites.py` refuses a plan with more). The cap was 6 reads
  until 9 December 2026; the owner raised it to 8 that day so the home page, the listing,
  the soft-404 page and the page past the end all fit. Shopify stores answer from one
  shared edge, so a shard paces all of its Shopify stores as one host (since the second run; the first met 84 rate limits on
  Shopify stores read in parallel). Both reads name `scrapewatch-battle/0.1
  (+https://github.com/siddharthkumarx/scrapewatch)` in the user agent; the browser appends
  it to Chromium's own.
- Public pages only: no login, cart, checkout, account or search pages (`battle/sites.py`
  refuses those paths), no personal data.
- Sites whose Terms name automated access are skipped, and the check is recorded. Large
  marketplaces, search engines and social networks are never read (`battle/polite.py`).
- No page body is stored anywhere. Per-site files hold only what scrapewatch already
  records: status, the allow-listed headers, cookie names, title, short markers, sizes, and
  the labels; the review queue adds a text excerpt of at most 300 characters. All of that is
  private (next section).
- The real-data rule applies: every number in public files comes from a committed run with
  its date and a link; public files name practice sites only and every other site by tier
  and category.

## Public and private

Per-site battle data is private since 9 December 2026. It lives in a private vault
repository, in a folder named after this repository:

| Vault file | What it holds |
|---|---|
| `sites.yaml` | the site list: hosts, pages, robots and Terms results with dates, skipped sites |
| `candidates.yaml` | the candidates the survey reads |
| `labels.yaml` | the review labels |
| `results/<run>/` | the full `metrics.json` (with the disagreements) and `sites/<host>.json` |
| `review/<run>/queue.json` | the review queue, with its text excerpts |

This repository holds aggregates only: `proof/runs/<run>.json` (the metrics without the
review queue and the disagreements, which name sites; their sizes are kept under
`review`), the [proof/](../proof/) folder, the table of runs below, the README section and
its picture. No public file, commit message, workflow log or artifact holds a host, URL,
store or brand name, per-site row, feature, label or excerpt: the workflow's logs print
counts, no job uploads an artifact, and the disagreements issue lists counts by kind, truth,
label and rule, and adds groups of fewer than five pages up in one line (tier, category,
page and vendor are left out: a row of one or two pages could point at a site). `tests/test_no_site_names.py` (and
`python -m battle.leaks`, which the workflow runs before it commits) fails when a public
file holds a URL that is not a practice site or a service the project uses, or, where the
vault is checked out, any host from the vault's lists; it reports file and line only.

Earlier runs committed their site list, labels and per-site files to this repository; they
were moved to the vault on 9 December 2026. Their copies in the git history before that
date, and the real names of the benchmark's three stores in older paths, are to be removed
by a history rewrite that only the owner can run
([maintainers-leak-cleanup.md](maintainers-leak-cleanup.md)); until it has run, they are
still reachable in the history. The three stores of the benchmark in docs/benchmarks.md are
named `shopify-store-a.invalid` to `shopify-store-c.invalid` in public files since the
same day.

The code finds the vault at `$BATTLE_VAULT_DIR`, else at `vault/<repository>` in the
checkout (`vault/` is git-ignored); code that needs it stops when it is missing
(`battle/vault.py`).

## The site list

The vault's `sites.yaml`, built by `python -m battle.build_sites` from its `candidates.yaml`
(the survey prints counts; `--verbose` adds a line per host, for a maintainer's own
terminal only).
Every site is in one of five tiers, set by what the survey's read of its home page showed
(first match). The tiers are strata, kinds of site, not levels of difficulty: in the run of 9
December the guard did best on `protected` sites, whose refusals carry error statuses, and
worst on `js` and `public` ones; how hard a page was to label followed its status class
(2xx or not, see the splits), not its tier.

| Tier | Sites | Recognised by |
|---|---|---|
| `practice` | practice sites and public theme stores made for testing | the candidate list |
| `platform` | stores on Shopify, WooCommerce, BigCommerce or Magento | the platform's public signatures (`battle/platforms.py`) |
| `protected` | sites behind a bot defence: Cloudflare, Akamai, DataDome, HUMAN, Imperva, Kasada, AWS WAF, F5 | the bot product's cookie names or headers (`battle.edge.bot_defence`), or a refused home page |
| `js` | JavaScript-heavy sites: Next.js, Nuxt, Gatsby, Docusaurus, SvelteKit, Remix, Astro, Angular, single-page app shells | the framework's signatures (`battle.platforms.framework`) |
| `public` | public data sources and publishers: documentation, open-data portals, job boards, news, blogs | everything else |

A content network alone (a `cf-ray` header, an Akamai server header) is not a bot defence;
its bot product's cookie (such as `__cf_bm`, `_abck`, `datadome`) or header is. A protected
site is read only up to its first block or challenge, like every other site.
The survey reads robots.txt, the home page (to recognise the store platform), the Terms page
and the listing, with the same pace and user agent as the weekly run. Per site it records the
host, the category and kind, the pages, the item pattern, and the robots and Terms
results with the date checked. Candidates it cannot use stay in the file under `skipped`
with the reason (Terms that name automated access, robots.txt, no listing found, a platform
it does not recognise).

- Shopify stores and their Terms readings come from the public
  [ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor) list
  (`config/stores.yml`, Terms read on 2026-11-28).
- The Terms screen (`battle/terms.py`) fails closed: a Terms page that names robots,
  spiders, scrapers, crawlers, bots, data mining or automated means anywhere, other than in
  a sentence that only permits them, skips the site. No Terms page found is recorded as
  `none_found` and the site is kept.
- Sites whose home page refused the survey's own read (`survey: home 403`) are kept with the
  plan from the candidate list: they are the real refusals the catch rate needs. Their Terms
  were tried on the common paths; when those were refused too, the record says so.
- The listing is the platform's default listing, a category from a store's menu, the
  candidate's listing, or the home page. The item pattern comes from the platform, the
  candidate, `<article>` elements, or the link shape the listing repeats (compared with
  page 2 when the listing has pages); the page template from the candidate, the platform or
  the listing's own links to page 2 and on.
- The page past the end of a listing is the page after the last one the listing names
  ("Page 1 of 50", or the highest page linked). The survey probes up to 6 pages to find the
  first empty one and keeps it as a hint (a site already on the list keeps its hint); the
  weekly run takes the larger of the two.
- The soft-404 page is a path that does not exist next to the listing
  (`<listing folder>/sw-battle-no-such-page`, or the candidate's own missing path): an
  honest site answers 404; a soft 404 answers 200 with a "not found" page, the front page, or
  a normal-looking page.
- Shopify stores share one edge, so the survey asks it at most once a second across stores
  (each store at most once every 2 seconds), with at most four stores in flight.

## The two reads

`battle/run.py`, per site, at most four pages (`Site.plan`, eight reads): the home page
(when it is not the listing), the listing, the soft-404 page and, on a paginated site, the
page past the end. Under the earlier six-read cap (runs before 9 December 2026's second
round) a paginated site skipped its home page. Each page is read

1. **httpx** (the label that is scored): scrapewatch's `watch()` with the httpx hooks, a
   plain `httpx.AsyncClient` with the battle's user agent, redirects followed, no history
   (so no size baseline). The run records the features and the label.
2. **browser** (the second read: another engine from the same runner, seconds after the
   first, so not an independent view of the site): a fresh Chromium context, `goto` until load, then up
   to 8 seconds for the network to settle (an interstitial that moves on by itself gets that
   time). Images, media and fonts are not loaded, to keep the load light. The read records
   the final status, final URL, title, visible text length and item count.

Items are counted by the site's item pattern: product ids for stores (Shopify product
handles, WooCommerce `post-<id>`, BigCommerce and Magento product ids), links of the item
shape for other sites, or `<article>` elements. Past the end of a store's listing, items the
soft-404 page also links (menus, featured products; it is read just before) are left out.

Each read also records the battle's own reading of the page (`battle_marks`, in
`battle/text.py`, separate code from the guard's rules, though its lists name the same
widgets and scripts as the rules do): whether the title or the first lines
say the page does not exist, which captcha widget it shows (reCAPTCHA, hCaptcha, Turnstile,
DataDome, HUMAN, Arkose, GeeTest, AWS WAF) and which bot-check script it runs (Cloudflare,
Akamai, Imperva, Kasada, AWS WAF). Only the names are kept.

## Truth table

`battle/truth.py`, first match wins. H is the httpx read, B the browser read. "Content"
means status 2xx, at least 200 visible characters, and, for a listing, at least one item.
"Refused" means status 401, 403, 405, 407, 429, 451 or 503.

| # | Page | H | B | Truth |
|---|---|---|---|---|
| 1 | any | no answer | no answer | `unreachable` (not scored) |
| 2 | any | 429 | any | `rate_limit` |
| 3 | any | 401 | any | `login` |
| 4 | any | ends on a login path | ends on a login path, or no answer | `login` |
| 5 | any | 404 or 410 | 404 or 410 | `not_found` |
| 6 | any | another 4xx, not refused, says not found | the same status, says not found | `not_found` |
| 7 | soft-404 | 2xx | 2xx, says not found | `error_page` |
| 8 | soft-404 | 2xx, ends on the front page | 2xx, ends on the front page | `redirect` |
| 9 | soft-404 | content | content | review |
| 10 | past the end | 2xx, no items, but the listing's first page again | the same | `ok` |
| 11 | past the end | 2xx, no items | 2xx, no items (listing had 3 or more) | `empty` |
| 12 | past the end | 2xx, no items | 2xx, no items (listing had fewer than 3) | review |
| 13 | past the end | 2xx, items | 2xx, items | `ok` |
| 14 | any | content | content | `ok` |
| 15 | home | 2xx, 100+ characters | 2xx, same title, 100+ characters | `ok` |
| 16 | any | no page of its own (refused, showing it, or no content) | no content, a captcha widget | `captcha` |
| 17 | any | 4xx or 5xx | content | `challenge` |
| 18 | any | no page of its own (refused, running it, or no content) | no content, a bot-check script | `challenge` |
| 19 | any | refused | refused | `block` |
| 20 | any | 500, 502 or 504 | 500, 502 or 504 | `error_page` |
| 21 | home or listing | 2xx, no items, under 200 characters | content with items | `empty` (an app shell: only scripts fill it in) |
| 22 | any | content, 1,000+ characters | refused, or no answer | `ok` |
| 23 | home or listing | a full page | refused | `ok` |
| 24 | any | anything else | | review |

"Another 4xx" (row 6) is a status from 400 to 499 that is not a refusal (such as 400 or
422), both reads getting the same one and both saying the page does not exist; a bot-check
script the site embeds in every page does not make such a page a refusal. "The listing's first
page again" (row 10) means the same number of items as the listing's first page before the
items a store's menus also show are left out (at least 3), and visible text within 2% of
that page's, in each read: the page number past the end is ignored and page 1 is served.
"A full page" (rows 16, 18 and 23) is a 2xx read with at least 1,000 visible characters and no
captcha widget or bot-check script of its own: when only the browser meets a check, the
scored read was not refused, so the page is not a captcha or a challenge for it.

The truth never reads scrapewatch's label or features: only statuses, final URLs, visible
text, titles and item counts that the battle measures itself (`battle/text.py`).

## Scoring

A label is right when it is one the truth accepts:

| Truth | Accepted labels |
|---|---|
| `ok` | `ok` |
| `not_found` | `ok`, `error_page`, `empty` (the status already says it) |
| `empty` | `empty`, `error_page` |
| `error_page` | `error_page`, `empty` |
| `challenge`, `block`, `captcha`, `rate_limit` | `block`, `challenge`, `captcha`, `rate_limit` (all mean: no data, stop) |
| `login` | `login`, `redirect` |
| `consent` | `consent`, `redirect` |
| `redirect` | `redirect`, `login`, `consent` |

- **False-alarm rate**: pages that were fine (truth `ok` or `not_found`) and got a label the
  truth does not accept, over all fine pages.
- **Catch rate**: problem pages (truth `empty`, `error_page`, `challenge`, `block`,
  `captcha`, `rate_limit`, `login`, `consent` or `redirect`) that got an accepted label, over
  all problem pages; also per truth label, per tier and per edge vendor (the battle's own
  reading of the headers and cookie names, `battle/edge.py`).
- **Intervals**: every rate carries its 95% Wilson score interval from the run's own counts
  (`battle.metrics.wilson`); the false-alarm rate also its 95% upper bound (0 of 645 is at
  most 0.6%).
- **Cases**: the truth labels counted per run (`cases` in `metrics.json`), also by page. The
  battle wants at least 200 cases each of `block`, `challenge`, `captcha` and `empty`, and
  2,000 fine pages, per run; a label below that is marked next to its number in the README
  and in proof/, not hidden. A refused site ends at its first refusal, so each site gives
  at most one block, challenge or captcha: those counts are bounded by the protected sites
  that refuse the battle's reads.
- **Confusion matrix**: truth label by scrapewatch label, every scored page.
- **Splits** (`proof/splits/<run>.json`, `python -m battle.splits`, counts only; added after
  the 11 Dec audit): the catch rate by the status class of the scored read (2xx and any
  other status); a status-only baseline scored with the same families (2xx `ok`, 404 and 410
  `error_page`, 401 `login`, 429 `rate_limit`, 5xx `error_page`, any other status `block`)
  with the pages only the guard or only the baseline caught; the false alarms on pages with
  content (truth `ok`) apart from the missing-path probes; the share of HTTP 429 among the
  problem pages and the catch rate without them; and, for refusals, how often the guard gave
  the exact label rather than one of its family. The weekly run writes them beside
  `proof/runs/<run>.json`; for the four earlier runs they were computed from the per-site
  files as each run recorded them, and give the published counts again (258 of 360 and
  1 of 2,335 for `battle-2026-12-09-r2`).
- **Cost per 1,000 usable records**, per category: the wire bytes of every httpx read
  (scrapewatch's measured bytes), priced at the assumed $0.8/GB (datacenter) and $8/GB
  (residential) of docs/benchmarks.md, over the items on listing and past-the-end pages that
  were truly fine and labelled `ok`.
- Counts: sites listed, reached and skipped by Terms; pages planned, read, skipped by
  robots.txt, not read after a refusal, unreachable, in review, and scored. From the next
  run on a run file holds no page count for the sites the Terms screen left out
  (`pages.skipped_terms` was three times the site count, a guess); the site count
  (`sites.skipped_by_terms`) stands in the README beside the rates, with the selection it
  means.
- **Unseen pages, from the next run on** (`unseen` in the run file, `battle/unseen.py`). A
  rate measured on pages the rules were fixed on says how well the fixes fit them. A page
  counts as unseen when no earlier stored run read its site, when the labels are the ones
  the run read with (a re-scored run is never unseen), and when a truth that came from
  review is signed (`by` and `at` on its label). The rule is code, so nobody decides it
  run by run; it is stricter than needed on purpose. The run's own rates are not touched:
  the unseen rates stand beside them with their own intervals. No published run has this
  part, and none is given one after the fact.
- **A run file says how often it was computed** (`run.revisions`, from the next run on): one
  entry per computation with its time and the label set used (how many labels, a hash of
  their keys and truths, and how many are not signed). When review labels change a published
  run, the file itself shows a second entry with another label set.
- **Configured mode, a second number beside the guard's.** A page past the end of a store
  usually looks like any other page of the site: its title, menus, footer and text are all
  there, and only the item grid is missing. Nothing in one plain response says "this should
  have had items", so the guard alone, unconfigured, cannot know it. A real user does know:
  they scrape the listing because it has items, and they tell their scraper what an item
  is. The configured mode scores that user: on a site where the browser's read of the
  first listing page counted items (the listing's expected item count), a listing page or
  the page past its end that answers 2xx with none of the site's items is labelled `empty`;
  every other label is the guard's own. A page that repeats the first listing page (the
  same raw item count and text within 2%) keeps its items. It is published as
  `configured` in `metrics.json`, with its own false-alarm and catch rates and intervals,
  always beside the unconfigured numbers, which stay the headline. Two limits, said
  plainly: the item count it uses is the battle's own (the same count the truth table
  reads), so this number is an upper bound for a user whose item selector is as good as
  the battle's; and scrapewatch's guard takes no item selector today, so the mode measures
  what a user's record checks give together with the guard, not the guard alone.

## Review queue

Pairs the table cannot decide go to the vault's `review/<run>/queue.json`: the features of
both reads and a text excerpt of at most 300 characters. Each has a key (a hash of host,
page and both reads' status and title), so the same answer next week has the same key. The
maintainer labels the queue in the vault's `labels.yaml` with a one-line reason; the
owner's review is the final say. Labels
apply when metrics are computed; a pair without a label is counted as "in review" and is
not scored.

From the next run on the queue and the pair files do not show the guard's label or its rule:
whoever decides what a page truly was must not see what the answer will be scored against
(the label stays in the run's site file). A label says who decided it and when the owner
agreed (`by:` and `at:` beside `key:` and `truth:`); a label without them still applies to
the run's own rates, is counted as unsigned in the run file, and its page does not count as
unseen.

## Automation

`.github/workflows/battle.yml`, every Sunday and on demand:

Every job first checks that the secrets `BATTLE_VAULT_KEY` (a deploy key with write access
to the vault) and `BATTLE_VAULT_REPO` (the vault's name, kept as a secret so no public file
names it) are set, and checks the vault out over SSH (`actions/checkout` with `repository`
and `ssh-key`). Without them the run fails and publishes nothing.

1. `read`: 20 shards in parallel, six sites at a time per shard; a shard stops reading after
   20 minutes so each job stays under 30. A site's shard is the CRC32 of its host, so a host
   is read by one job only. Each shard pushes its features and review files to the vault
   (`staging/<workflow run>/shard-<n>/`); a shard that cannot push fails, and then the run
   publishes nothing. The vault's key is removed from the machine before the first outside
   page is loaded and comes back only for that push, after the browser is closed. A shard
   whose runner GitHub shuts down ends without pushing: its sites
   count as not reached, and the publish gate decides. One browser read gets 60 seconds in
   all and one site 7 minutes (pacing waits included), so a page whose script never yields
   cannot stall a shard. The log prints counts only.
2. `publish`, first step: the run's Actions minutes (every job's wall time from the jobs
   API, `battle/actions.py`) go into the metrics under `run.actions`, with the slowest
   shard, whether every shard stayed under 30 minutes, and the shards pushed, lost and
   failed. A failed push, or jobs that cannot be read, stop the run here.
3. `publish`: merges the shards from the vault, applies the vault's `labels.yaml`, computes
   the metrics and passes them through scrapewatch's own publish gate: a run that reached
   fewer than 70% of the listed sites is held and not published. A published run goes to
   the vault first (`results/<run>/`, `review/<run>/`; the staging folder is removed); if
   that push fails, nothing public is written. Then `python -m battle.leaks` checks every
   public file, and github-actions[bot] commits `proof/runs/<run>.json` with the README
   section, `docs/images/battle.svg`, the table of runs below and the [proof/](../proof/)
   folder (`README.md`, `history.csv`, `trend.svg`), all rewritten from `proof/runs/` by
   `scripts/visuals/battle_visual.py` and `scripts/visuals/proof.py`. New disagreements (a
   page whose label the truth does not accept, not in the previous run) open or update the
   one issue labelled `battle`, with counts only.

To rebuild a run's metrics after labelling the queue, without reading the sites again (the
vault checked out): `python -m battle.metrics --in vault/<repository>/results/<run> --id <run>
--date <date>`.

To score a stored run with newer rules and truth table, again without reading a site: add
`--rescore`. Every page's stored features are labelled again with the bundled rules and its
truth decided again; the result goes to the vault (`results/<run>/rescored-<rules>/`) and to
`proof/rescored/<run>.json`, and the run's own files stay as they were published. Two
things cannot be scored again this way: a rule that matches the page body (the run stores
features, not bodies) keeps the label it gave when it ran if the same pattern is still in
the same rule, and decoding (a page decoded differently now) keeps its stored text counts.
A re-scored stored run is never called a battle run: the next weekly run is the fresh
measurement.

## Improvement loop

For every false alarm and every miss: add or fix a guard rule that names a vendor signal or
a generic pattern (never one host), add a fixture built from the recorded features (no page
body; a `body_window` holds at most the matched sentence), bump `rules_version`, re-run, and
record the numbers before and after here.

### Runs

Written by `scripts/visuals/battle_visual.py` from `proof/runs/`; a test fails
when this table and the committed runs differ.

| Run | Rules | Sites reached | Pages scored | False alarms | Problems caught | Empty pages caught | Redirects caught | Rate limits met | In review |
|---|---|---|---|---|---|---|---|---|---|
| [battle-2026-12-08](../proof/runs/battle-2026-12-08.json) | 2026.11.0 | 293 of 293 | 765 | 0.5% (3 of 617) | 65.5% (97 of 148) | 0 of 46 | 0 of 4 | 84 | 2 |
| [battle-2026-12-08-r2](../proof/runs/battle-2026-12-08-r2.json) | 2026.12.0 | 292 of 293 | 790 | 0% (0 of 645) | 60.7% (88 of 145) | 5 of 61 | 4 of 4 | 66 | 4 |
| [battle-2026-12-09](../proof/runs/battle-2026-12-09.json) | 2026.12.0 | 990 of 1000 | 2,668 | 0.4% (10 of 2,301) | 71.4% (262 of 367) | 8 of 93 | 0 of 3 | 126 | 7 |
| [battle-2026-12-09-r2](../proof/runs/battle-2026-12-09-r2.json) | 2026.12.1 | 989 of 1000 | 2,695 | 0.04% (1 of 2,335) | 71.7% (258 of 360) | 8 of 96 | 0 of 3 | 122 | 9 |
| [battle-2026-12-13](../proof/runs/battle-2026-12-13.json) | 2026.12.1 | 989 of 1000 | 2,649 | 0.04% (1 of 2,296) | 74.5% (263 of 353) | 8 of 83 | 0 of 3 | 127 | 32 |
| [battle-2026-12-20](../proof/runs/battle-2026-12-20.json) | 2026.12.4 | 987 of 1000 | 2,673 | 0.04% (1 of 2,329) | 71.2% (245 of 344) | 10 of 101 | 0 of 2 | 102 | 28 |
| [battle-2026-12-27](../proof/runs/battle-2026-12-27.json) | 2026.12.5 | 983 of 1000 | 2,595 | 0.6% (14 of 2,244) | 82% (288 of 351) | 18 of 76 | 2 of 2 | 132 | 16 |

### Re-scored stored runs

Written by `scripts/visuals/battle_visual.py` from `proof/rescored/` and `proof/runs/`;
a test fails when this section and the committed files differ. A re-scored stored run is
a weekly run scored again from the features it stored, with newer rules and truth table
(`python -m battle.metrics --rescore`): no page is read again, so it is not a new battle
run, and the run's own file stays as it was published.

#### battle-2026-12-09: rules 2026.12.0, re-scored with 2026.12.2

As published: [`proof/runs/battle-2026-12-09.json`](../proof/runs/battle-2026-12-09.json).
Re-scored:
[`proof/rescored/battle-2026-12-09.json`](../proof/rescored/battle-2026-12-09.json), 22
labels and 13 truths changed, 0 pages read. Intervals are 95% Wilson intervals.

| | As published (2026.12.0) | Re-scored (2026.12.2) | Re-scored, configured mode |
|---|---|---|---|
| Pages scored | 2,668 | 2,675 | 2,675 |
| False alarms | 10 of 2,301 (0.4%, upper bound 0.8%) | 3 of 2,312 (0.1%, upper bound 0.4%) | 3 of 2,312 (0.1%, upper bound 0.4%) |
| Problems caught | 262 of 367 (71.4%, 66.6–75.8%) | 273 of 363 (75.2%, 70.5–79.4%) | 350 of 363 (96.4%, 94–97.9%) |
| Empty pages caught | 8 of 93 (4.4–16.1%) | 10 of 93 (5.9–18.7%) | 87 of 93 (86.6–97%) |
| Error pages caught | 6 of 13 (23.2–70.9%) | 10 of 13 (49.7–91.8%) | 10 of 13 (49.7–91.8%) |
| Challenges caught | 28 of 34 (66.5–91.6%) | 33 of 33 (89.6–100%) | 33 of 33 (89.6–100%) |
| Blocks caught | 24 of 25 (80.5–99.3%) | 24 of 25 (80.5–99.3%) | 24 of 25 (80.5–99.3%) |
| Captchas caught | 68 of 71 (88.3–98.6%) | 68 of 68 (94.7–100%) | 68 of 68 (94.7–100%) |
| Rate limits caught | 126 of 126 (97–100%) | 126 of 126 (97–100%) | 126 of 126 (97–100%) |
| Login walls caught | 2 of 2 (34.2–100%) | 2 of 2 (34.2–100%) | 2 of 2 (34.2–100%) |
| Redirects caught | 0 of 3 (0–56.1%) | 0 of 3 (0–56.1%) | 0 of 3 (0–56.1%) |
| In review | 7 | 0 | 0 |

#### battle-2026-12-09-r2: rules 2026.12.1, re-scored with 2026.12.2

As published:
[`proof/runs/battle-2026-12-09-r2.json`](../proof/runs/battle-2026-12-09-r2.json).
Re-scored:
[`proof/rescored/battle-2026-12-09-r2.json`](../proof/rescored/battle-2026-12-09-r2.json), 6
labels and 14 truths changed, 0 pages read. Intervals are 95% Wilson intervals.

| | As published (2026.12.1) | Re-scored (2026.12.2) | Re-scored, configured mode |
|---|---|---|---|
| Pages scored | 2,695 | 2,704 | 2,704 |
| False alarms | 1 of 2,335 (0.04%, upper bound 0.2%) | 1 of 2,347 (0.04%, upper bound 0.2%) | 1 of 2,347 (0.04%, upper bound 0.2%) |
| Problems caught | 258 of 360 (71.7%, 66.8–76.1%) | 264 of 357 (73.9%, 69.2–78.2%) | 344 of 357 (96.4%, 93.9–97.9%) |
| Empty pages caught | 8 of 96 (4.3–15.6%) | 10 of 96 (5.8–18.1%) | 90 of 96 (87–97.1%) |
| Error pages caught | 6 of 12 (25.4–74.6%) | 10 of 13 (49.7–91.8%) | 10 of 13 (49.7–91.8%) |
| Challenges caught | 27 of 28 (82.3–99.4%) | 27 of 27 (87.5–100%) | 27 of 27 (87.5–100%) |
| Blocks caught | 25 of 26 (81.1–99.3%) | 25 of 26 (81.1–99.3%) | 25 of 26 (81.1–99.3%) |
| Captchas caught | 68 of 71 (88.3–98.6%) | 68 of 68 (94.7–100%) | 68 of 68 (94.7–100%) |
| Rate limits caught | 122 of 122 (97–100%) | 122 of 122 (97–100%) | 122 of 122 (97–100%) |
| Login walls caught | 2 of 2 (34.2–100%) | 2 of 2 (34.2–100%) | 2 of 2 (34.2–100%) |
| Redirects caught | 0 of 3 (0–56.1%) | 0 of 3 (0–56.1%) | 0 of 3 (0–56.1%) |
| In review | 9 | 0 | 0 |

### First loop: rules 2026.11.0 to 2026.12.0

What the first run (`battle-2026-12-08`) found, read from its `disagreements` and review queue:

- **False alarms.** `generic.error_page.soft_404` matched the number 404 anywhere in a
  title, so two fine pages were labelled `error_page`; it now counts 404 only as an error
  code (alone, before a separator or error words, or after
  "error"). `generic.rate_limit.text` labelled an honest 404 page that mentions "too many
  requests"; it now needs a status a rate limit answers with (200, 403, 429 or 503).
- **Meta-refresh stubs.** Four documentation sites answer their home page with a small page
  whose only content is `<meta http-equiv="refresh" content="0; url=...">`; three were
  labelled `empty` and one `ok`. New rule `generic.redirect.meta_refresh` labels them
  `redirect`; a page that reloads itself after a delay is not matched.
- **Empty pages past the end.** None was caught. New rule `generic.empty.no_results` reads
  the stock empty-state sentences of WooCommerce ("No products were found matching your
  selection"), Magento ("We can't find products matching the selection") and BigCommerce
  ("There are no products listed under this category"), and, on a page with under 3,000
  characters of visible text, element text such as "No products found", "There are no
  products in the list" or "0 items". Only text that starts an element counts, never the
  same words in a script.
- **Rate limits met by the battle itself.** Every rate limit in the first run was a Shopify
  store (behind Cloudflare) read while other Shopify stores of the shard were read in
  parallel. The guard labelled all of them correctly, but they were the battle's own doing:
  Shopify stores share one edge. From the second run, a shard paces all its Shopify stores
  as one host. Fewer rate limits also means fewer problem pages, so the catch rate's base
  changes between the two runs; compare the rows per label.

What the second run (`battle-2026-12-08-r2`, rules 2026.12.0) showed, against the table
above:

- No false alarm. The two rules that caused them no longer fire on the same pages.
- All four meta-refresh stubs are labelled `redirect`.
- `generic.empty.no_results` caught empty pages past the end on five sites (three practice
  sites, one store platform, one public data source); it caught none on Shopify stores, as
  expected (below).
- Rate limits went down but did not go away. Every one left is a Shopify collection page
  that answered 429 to the plain httpx read and 200 to the browser a few seconds later, so
  pacing alone does not explain it: Shopify's edge treats the two clients differently. The
  guard labels every one `rate_limit`, and the battle stops reading that store for the run.

What the guard still cannot see, and why:

- **Most empty pages past the end look like full pages in their first 64 KiB.** A Shopify
  collection page past the end keeps its header, menus, filters and inline scripts; its
  first 64 KiB are the same as page 1's but for the page number, and the empty-state text
  (or the empty product list in the analytics script) sits hundreds of kilobytes further
  down. The guard reads only the first 64 KiB of a body (docs/decisions.md, D25), and the
  battle gives each site a fresh history, so the size baseline that `generic.empty.small_vs_baseline`
  needs is not there either. These pages are what scrapewatch's record checks are for: a
  run whose pages yield no records is held by the row-count check against earlier runs (the
  real run in the README's first picture). The battle scores the guard's page label alone,
  on a first run, which is its hardest case.
- **Soft 404s that serve the home page.** A path that does not exist answering 200 with the
  site's normal page has no signal in a single response.

### Second loop: rules 2026.12.0 to 2026.12.1

What the first run on the full list
([`battle-2026-12-09`](../proof/runs/battle-2026-12-09.json), rules 2026.12.0) found, read
from its disagreements and its review queue of 87 pairs (80 labelled by the maintainer, 7 left
to the owner: stores far past the end where the two reads count items differently):

- **The truth table was wrong twice, and both mistakes are fixed in the table, not in the
  guard.** A path that does not exist and answers 404 was called a `challenge` when a script
  then sent the browser to the home page; it is `not_found`. An empty 202 (the answer of a bot
  check, such as AWS WAF's challenge action) that the browser got past was called an app shell
  (`empty`); it is a `challenge`. The maintainer had labelled the same pairs this way by eye
  in the review queue, and all 14 pairs that both decided agree. The stored run was scored
  again with the corrected table (`python -m battle.metrics --redecide`, 24 pages changed),
  so it reads 10 false alarms in 2,301 fine pages (0.4%, 95% upper bound 0.8%) and 262 of
  367 problems caught (71.4%, 66.6–75.8%); this is the "before" for the loop below.
- **False alarms on honest 404 pages.** Eight of the ten false alarms were a site's own 404
  page: five showed the cookie banner (`generic.consent.wall`), two carried Imperva's script
  (`imperva.challenge`) and one a contact form with an hCaptcha widget (`hcaptcha.captcha`).
  The captcha widget rules, `imperva.challenge` and `generic.consent.wall` now need a status
  a captcha, challenge or consent wall answers with; a 404 or 410 is the server saying the
  page does not exist.
- **Two false alarms were pages the guard could not decode.** They came as text/html
  without a charset and declared a legacy charset in a `<meta>` tag. The guard now reads
  a charset declared in the first 4 KiB of the page after the Content-Type header's.
- **A bot check the guard did not know.** Five pages answered a small page titled "Client
  Challenge" (a bot-check product's stock title) that only runs a script. New rule
  `generic.challenge.client_challenge`: that stock title on a page under 20 KB.
- **A server error in a big page.** A path that does not exist answered 200 with a page
  titled "Server Error" that was larger than the guard's window, so the short-page condition
  never held. `generic.error_page.title` now also matches a title that is nothing but
  "Server Error", "Internal Server Error" or "Error 5xx", on a page of any size.

What this loop does not fix, and why:

- **Empty pages past the end (8 of 93 caught).** A probe of the missed pages on the same day
  (robots.txt checked, the battle's user agent and pace, no body kept; 82 pages answered)
  found an empty-state sentence such as "No products found" or "There are no products
  listed under this category" on 33 of them. 31 of those 33 pages are longer than the
  guard's 64 KiB window, and the sentence sits behind the head's inline scripts, the header
  and the menus. A window that started at `<body>` instead would reach the sentence on 7 of
  the 33. The guard keeps its 64 KiB window (docs/decisions.md, D25); scrapewatch's record
  checks are what catch these pages (a run whose pages yield no records is held).
- **Soft 404s that serve the home page, and app shells.** A missing path that answers 200
  with the site's normal page, or a JavaScript site whose not-found message only the browser
  renders, has no signal in a single plain response.
- **Too few cases for four labels.** One refusal stops a site for the run, so block,
  challenge and captcha stay well under 200 cases per run; the README says so next to each
  number.

What the re-run ([`battle-2026-12-09-r2`](../proof/runs/battle-2026-12-09-r2.json), rules
2026.12.1, [workflow run](https://github.com/siddharthkumarx/scrapewatch/actions/runs/48312174083))
showed, against the re-scored first run; intervals are 95% Wilson intervals:

| | Before (2026.12.0) | After (2026.12.1) |
|---|---|---|
| Sites reached | 990 of 1,000 | 989 of 1,000 |
| Pages scored | 2,668 | 2,695 |
| False alarms | 10 of 2,301 (0.4%, upper bound 0.8%) | 1 of 2,335 (0.04%, upper bound 0.24%) |
| Problems caught | 262 of 367 (71.4%, 66.6–75.8%) | 258 of 360 (71.7%, 66.8–76.1%) |
| Challenges caught | 28 of 34 (66.5–91.6%) | 27 of 28 (82.3–99.4%) |
| Captchas caught | 68 of 71 (88.3–98.6%) | 68 of 71 (88.3–98.6%) |
| Blocks caught | 24 of 25 (80.5–99.3%) | 25 of 26 (81.1–99.3%) |
| Empty pages caught | 8 of 93 (4.4–16.1%) | 8 of 96 (4.3–15.6%) |
| Error pages caught | 6 of 13 (23.2–70.9%) | 6 of 12 (25.4–74.6%) |

- None of the eight false alarms on honest 404 pages came back, and the pages that declare
  their charset in a `<meta>` tag are decoded and labelled `ok`.
- The one false alarm left is a "Client Challenge" page on a home page: httpx got the small
  interstitial, the browser got the site, and the truth table counts the interstitial's few
  hundred characters as content on a home page. By eye it is a
  challenge; the table is left as it is and the false alarm is counted.
- The catch rate overall did not move: its largest part, empty pages past the end, is the
  limit described above. The two runs read the same sites on the same day, so the rows per
  label compare directly; their bases differ by a few pages because sites answer
  differently from one read to the next.
- Review queue after the re-run: 13 pairs, 4 labelled by the maintainer (three where httpx
  got no answer, one where only the browser was refused), 9 left to the owner.

### Third loop: rules 2026.12.1 to 2026.12.2

Every miss of [`battle-2026-12-09-r2`](../proof/runs/battle-2026-12-09-r2.json) (rules
2026.12.1) was read from its stored features and both reads of each pair, by group. Each
group is one of three things: (a) the guard misses a generic signal it can see, so a rule
is added or fixed; (b) the truth table is wrong for these pages, so the table is fixed;
(c) the guard cannot know it without what a user configures, so the configured mode
measures it (see [Scoring](#scoring)). The numbers before and after, label by label, are in
[Re-scored stored runs](#re-scored-stored-runs) above: both runs of 9 December scored again
from their stored features with rules 2026.12.2 and the fixed table, no page read again.
The weekly run of 13 December is the fresh measurement.

- **Empty pages labelled `ok` (86: 83 decided by the table, 3 by the review queue).** Mostly
  store pages past the end (Shopify and BigCommerce above all) and open-data catalogues
  past their last page. Their titles, menus and text are those of a normal page, and on
  most stores the window ends in the head's scripts, so no generic signal is there.
  - (b) Four were not empty: store listings past their last page served the first listing
    page again, with the same items and the same text in both reads. A scraper gets items
    there, so the table now calls such a page `ok` (a repeat of page one, not an empty
    page).
  - (a) Two were home pages that are app shells: a 200 HTML page read whole with no
    visible text at all. New rule `generic.empty.app_shell`: a 200 HTML page the guard
    read whole with fewer than 20 characters of visible text and no captcha widget. A
    page longer than the 64 KiB window is never matched, and a page whose window could not
    be decoded never counts as short (fixed in the same round).
  - (c) The rest need the listing's expected item count, which only the user knows.
    Unconfigured, 10 of 96 empty pages are caught after the re-score; in the configured
    mode 90 of 96, with no false alarm added.
- **Error pages labelled `ok` (6).** (a) Three were small app shells that answer 200 for a
  path that does not exist (small pages with almost no visible text): the new
  app-shell rule labels them `empty`, which the truth `error_page` accepts. Three are left:
  two app shells longer than the window, and one page whose not-found text only a body
  pattern could find, which a re-score of stored features cannot measure.
- **Redirects labelled `ok` (3).** Paths that do not exist, answered by a redirect to the
  site's front page. A rule for "sent to the front page" would catch them but also fires
  on four pages that were fine (three pages past the end that a store sends to its front
  page, one missing path the review queue labelled not found), so it was not shipped
  (false alarms must not rise). Left for the owner's decision:
  whether a page past the end sent to the front page is a redirect.
- **Captchas labelled `ok` (3).** (b) Listing pages where the plain read got the full page
  (thousands of characters of text) and only the browser met a Cloudflare Turnstile check.
  The table had let the browser's captcha decide; a captcha or challenge that only the
  browser met now decides only a page whose plain read has no page of its own, and a home
  or listing page whose plain read got the full page is `ok` when only the browser was
  refused.
- **Challenge labelled `ok` (1).** (b) A not-found page with a 4xx status other than 404 in
  both reads, with a bot defence's script on it; the maintainer had labelled five pairs of
  the same shape `not_found`. The
  table now calls another 4xx that both reads show as a not-found page `not_found`.
- **Captchas labelled `block` (3) and challenges labelled `block` (5).** Already caught: the
  plain read got a plain 403 block page, and only the browser saw the vendor's widget or
  script, or got through. All four refusal labels mean "no data, stop", so no change.
- **Review queue.** The nine pairs left to the owner were labelled by the maintainer with
  a one-line reason each, for the owner's review (four `empty`, four `ok`, one
  `error_page`); a page past the end that repeats the first listing page is `ok`, one with
  fewer items or no items is `empty`.
- **Left as it was.** The one false alarm (the "Client Challenge" home page, see the second
  loop), one empty page labelled `challenge` and one labelled `consent`, one block labelled
  `error_page` (a 503 in both reads).

### Refusals with a success status: rules 2026.12.3

The 11 Dec audit (finding W-01) showed that most vendor groups needed status 403 or 503, so
the same refusal page sent with HTTP 200 was labelled `ok`. Rules 2026.12.3 add groups for
200 and 202 (never 404 or 410) that need a vendor marker or stock title and little visible
text, and a rule for F5's default blocking page ([docs/guard-rules.md](guard-rules.md)).

- **How they were made.** From the vendors' public page signatures, with the audit's seven
  repro pages in view; those pages are tests now
  (`tests/guard/test_success_status_refusals.py`), so passing them shows only that the groups
  catch the pages they were written for.
- **What they change on real pages: nothing yet.** The four stored runs were labelled again
  from their stored features with 2026.12.2 and with 2026.12.3: 0 of 6,940 stored reads
  change. The battle's reads met no vendor refusal page with a success status: of the 360
  problem pages of `battle-2026-12-09-r2`, the 2xx ones were 96 empty pages, 9 challenges
  (7 empty HTTP 202 answers of AWS WAF and 2 small interstitials, all caught), 8 error
  pages, 3 redirects, and the 3 captchas of the third loop, where the plain read got the full
  page. The F5 marker is new, so a stored run cannot show it; the next weekly run reads it.
- **What the README says about it.** It no longer promises that the guard catches refusal
  pages that look like success: it shows the catch rate by status class beside the
  headline, with the status-only baseline, the share of rate limits and the exact-label
  agreement (the splits above), and says the rates of a run on rules made from the same
  sites that day partly measure the pages the rules were fixed on.
### Error statuses, redirects and text rules: rules 2026.12.4

From the same audit (findings W-11 to W-13), with its cases as tests
(`tests/guard/test_error_status_and_name_cases.py`): every other 4xx is `error_page` (404 and
410 stay `ok`), 451 and 999 are `block`, every 5xx is `error_page`; final-URL rules need a real
move and a new keyword; the soft-404 title rule needs the error as a whole part of the title on
a long page; the generic empty-listing sentence must name what a listing holds or be the whole
element text ([docs/guard-rules.md](guard-rules.md)).

- **On the stored runs.** Labelled again from their stored features with 2026.12.3 and with
  2026.12.4, no scored page changes its outcome: six reads with status 422 become
  `error_page` (five not scored, and one challenge that stays a miss), and 74 reads of
  `battle-2026-12-09-r2` whose final URL differs from the requested one only by scheme or a
  trailing slash carried no redirect keyword anyway.
- **What a stored run cannot show.** Three reads per run (past-end pages of practice sites and
  an open-data portal, truth `empty`) were labelled by the old generic empty-listing sentence.
  A stored run keeps no body, so a re-score cannot match the new expressions against them; if
  the next run loses all three, the catch rate of a run like `battle-2026-12-09-r2` would be 3
  pages lower.

- **The scheduled run of 13 December did not start** (no run of `battle.yml` that day as of
  10:00 UTC), so no committed run is yet a scheduled one, nor a fresh measure of rules
  2026.12.1 and later (pages read after the rules were fixed).
