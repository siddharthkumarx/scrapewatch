# The factory

Made-up answers of web servers and made-up scraper files, each with a known truth. The
factory asks one question of scrapewatch: did it say "ok" to something that is not ok, or
"bad" to something that is fine?

Nothing here touches the network, and the same seed gives the same cases on every machine.
The numbers it prints are about these made-up cases only. They are never mixed with the
numbers measured on real sites in `proof/`.

## Run it

```bash
uv run python -m tests.factory            # pages and files, about 40 minutes
uv run python -m tests.factory --pages    # pages only, a few seconds
uv run python -m tests.factory --files --big 20000   # files, with a smaller large file
uv run python -m tests.factory --out out/ # also writes every wrong answer as JSON
```

The normal test suite runs a fixed part of it in about 15 seconds (`test_fixed_part.py`):
every page, every bad file that 0.2.0 published, and the good files. `known.json` lists by id
the cases 0.2.0 got wrong and the cases that are still wrong. A fixed case that comes back
fails the test; so does a listed limit that is caught now, until it is taken off the list.
The work runs in three programs side by side (`fixed.py`). `test_pairs.py` checks that every
pair of two factor values is in at least one case.

## Pages (`pages.py`)

A page case is what an integration hands to `Watch.record_response`: URL, final URL, status,
headers, body and the time the answer took.

- Good pages: shop listings, product pages, articles, tables, search results, JSON APIs,
  feeds, hand-written HTML, pages that write about HTTP errors and forum threads that quote
  refusal messages. Factors: ten languages, four lengths (the longest has more inline script
  than the guard's 64 KiB window), a cookie bar or modal, a captcha script that guards a form
  and blocks nothing, the scripts and cookies a protected site sends with a normal page,
  six encodings, cache headers, fast and slow.
- Bad pages: every kind of refusal at status 200, 202, 403, 429 and 503, bare, padded with
  script, and inside the shop's own look; a login wall; a consent wall in place of the page;
  an empty list; a soft 404; a page of another country; half a page; a stale page from a
  cache; JSON with an error inside and status 200; JSON with no rows.

The vendor pages are written from the vendors' public page signatures as the author knows
them. They are stand-ins: a page here can differ from what a vendor sends today, which is
why the factory's numbers stand apart from the measured ones.

## Files (`files.py`)

The good file is a price feed of 400 products that changes a little every day. A bad file is
that feed with one or two of thirteen defects: half of the rows gone, one column empty,
prices times 100, all values the same, a column renamed, duplicates, dates in the future,
yesterday's rows under today's date, a changed currency, a broken encoding, one row, no row,
a million rows. Each file is checked through `scrapewatch check --promote-to`, the publish
gate, in a setting made of three factors:

- `history`: `first` (no earlier run), `steady` (four good days before), `flawed` (four days
  before, each with two empty titles, so a feed that warns every day);
- `rules`: `none`, `quickstart` (the README's three fields), `full` (every protection the
  rules format offers, written for this feed);
- the format (CSV or JSONL) and a variant of each defect.

## Every pair

`pairs.py` builds the cases so that every value of one factor meets every value of every
other factor at least once (`test_pairs.py` proves it). Pages are built three times over,
with three seeds. Pairs that cannot exist are left out and listed in the code: a file with
no rows cannot also have duplicates, and a million-row file is checked in one setting per
pair because it takes minutes.

## How an answer is scored

- A bad page is "said ok though bad" when its label is not one of the problem labels
  (`ok` or `unknown`). "Right kind" means a label that fits (any refusal label for a
  refusal); "exact" means the one label that names it.
- A good page is "said bad though ok" when it gets a problem label.
- A bad file is "said ok though bad" when the verdict is pass. "Went live" counts the bad
  files the gate published: a warn publishes unless `--hold-on-warn` is given.
- A good file is "said bad though ok" when the verdict is not pass (for the flawed feed: when
  it is held; a warning about its two empty titles is right).
