# Battle test: scrapewatch on real public sites

Every week a GitHub Actions workflow reads about 300 public sites twice per page, once with
scrapewatch on plain httpx and once with a plain browser, decides from the pair what each
page really was, and scores scrapewatch's label against it. The results are committed under
`checks/results/battle-<date>/`; the README quotes the latest published run.

## The rules (never bent)

- Detection only. No bypass, no stealth or fingerprint changes, no CAPTCHA solving, no proxy
  or IP rotation. A refused page ends that site for the run: no further pages, no repeat.
- robots.txt is read for every URL, for the agent `scrapewatch-battle` (RFC 9309: a missing
  file allows all; a 5xx, 401 or 403 answer, or none, allows nothing).
- At most one request every 2 seconds per host, at most 6 page reads per site per run (three
  pages, two reads each). Both reads name `scrapewatch-battle/0.1
  (+https://github.com/siddharthkumarx/scrapewatch)` in the user agent; the browser appends
  it to Chromium's own.
- Public pages only: no login, cart, checkout, account or search pages (`battle/sites.py`
  refuses those paths), no personal data.
- Sites whose Terms name automated access are skipped, and the check is recorded. Large
  marketplaces, search engines and social networks are never read (`battle/polite.py`).
- No page body is stored in the repository. Committed files hold only what scrapewatch
  already records: status, the allow-listed headers, cookie names, title, short markers,
  sizes, and the labels. The review queue's text excerpts (at most 300 characters) live only
  in the workflow's artifact, which GitHub deletes after 7 days.
- The real-data rule applies: every number in public files comes from a committed run with
  its date and a link; the README and its visuals name practice sites only and every other
  site by category.

## The site list

`battle/sites.yaml`, built by `python -m battle.build_sites` from `battle/candidates.yaml`.
The survey reads robots.txt, the home page (to recognise the store platform), the Terms page
and the listing, with the same pace and user agent as the weekly run. Per site it records the
host, the category and kind, the three pages, the item pattern, and the robots and Terms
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
- The page past the end of a listing is the page after the last one the listing names
  ("Page 1 of 50", or the highest page linked). The survey probes up to 6 pages to find the
  first empty one and keeps it as a hint; the weekly run takes the larger of the two. Sites
  without pagination use a path that does not exist.

## The two reads

`battle/run.py`, per site: home, listing, past the end. Each page is read

1. **httpx** (the label that is scored): scrapewatch's `watch()` with the httpx hooks, a
   plain `httpx.AsyncClient` with the battle's user agent, redirects followed, no history
   (so no size baseline). The run records the features and the label.
2. **browser** (the independent read): a fresh Chromium context, `goto` until load, then up
   to 8 seconds for the network to settle (an interstitial that moves on by itself gets that
   time). Images, media and fonts are not loaded, to keep the load light. The read records
   the final status, final URL, title, visible text length and item count.

Items are counted by the site's item pattern: product ids for stores (Shopify product
handles, WooCommerce `post-<id>`, BigCommerce and Magento product ids), links of the item
shape for other sites, or `<article>` elements. Past the end of a store's listing, items the
home page also links (menus, featured products) are left out.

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
| 6 | past the end, a path that does not exist | answered | answered | review |
| 7 | past the end | 2xx, no items | 2xx, no items (listing had 3 or more) | `empty` |
| 8 | past the end | 2xx, no items | 2xx, no items (listing had fewer than 3) | review |
| 9 | past the end | 2xx, items | 2xx, items | `ok` |
| 10 | any | content | content | `ok` |
| 11 | home | 2xx, 100+ characters | 2xx, same title, 100+ characters | `ok` |
| 12 | any | 4xx or 5xx | content | `challenge` |
| 13 | any | refused | refused | `block` |
| 14 | any | 500, 502 or 504 | 500, 502 or 504 | `error_page` |
| 15 | any | content, 1,000+ characters | refused, or no answer | `ok` |
| 16 | any | anything else | | review |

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
  all problem pages; also per truth label and per edge vendor (the battle's own reading of
  the headers and cookie names, `battle/edge.py`).
- **Confusion matrix**: truth label by scrapewatch label, every scored page.
- **Cost per 1,000 usable records**, per category: the wire bytes of every httpx read
  (scrapewatch's measured bytes), priced at the assumed $0.8/GB (datacenter) and $8/GB
  (residential) of docs/benchmarks.md, over the items on listing and past-the-end pages that
  were truly fine and labelled `ok`.
- Counts: sites listed, reached and skipped by Terms; pages planned, read, skipped by
  robots.txt, not read after a refusal, unreachable, in review, and scored.

## Review queue

Pairs the table cannot decide are written to `review/<host>.yaml` in the workflow artifact
`battle-review` (7 days): the features of both reads and a text excerpt of at most 300
characters. Each has a key (a hash of host, page and both reads' status and title), so the
same answer next week has the same key. The maintainer labels the queue in
`battle/labels.yaml` with a one-line reason; the owner's review is the final say. Labels
apply when metrics are computed; a pair without a label is counted as "in review" and is
not scored.

## Automation

`.github/workflows/battle.yml`, every Sunday and on demand:

1. `read`: 10 shards in parallel, each under 30 minutes; a site's shard is the CRC32 of its
   host, so a host is read by one job only. Each shard uploads its features and review
   files as an artifact.
2. `publish`: merges the shards, applies `battle/labels.yaml`, computes `metrics.json` and
   passes it through scrapewatch's own publish gate: a run that reached fewer than 70% of
   the listed sites is held and not published. A published run is committed by
   github-actions[bot] to `checks/results/battle-<date>/` (`metrics.json` and
   `sites/<host>.json`). New disagreements (a page whose label the truth does not accept,
   not in the previous run) open or update the one issue labelled `battle`.

To rebuild metrics after labelling the queue, without reading the sites again:
`python -m battle.metrics --in checks/results/battle-<date> --out checks/results/battle-<date> --date <date>`.

## Improvement loop

For every false alarm and every miss: add or fix a guard rule that names a vendor signal or
a generic pattern (never one host), add a fixture built from the recorded features (no page
body), bump `rules_version`, re-run, and record the numbers before and after here.
