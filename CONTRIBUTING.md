# Contributing to scrapewatch

Thank you for helping. The most useful contributions are new guard rules (a block, challenge
or captcha page scrapewatch does not recognise yet), new normalizers (a unit or format the
cleaners should handle), and bug reports with a saved response or a failing record.

## Set up

```bash
git clone https://github.com/siddharthkumarx/scrapewatch
cd scrapewatch
uv sync --python 3.12 --group dev --extra httpx
git config core.hooksPath .githooks
```

Before every commit, all four must pass:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -m "not live"
```

Commit with `git commit -s` (a `Signed-off-by` line); the hook rejects other trailers.

## Add a guard rule in five steps

1. Save the response you saw (`curl -i URL > saved.http`, or the HTML from your scraper).
2. Run `scrapewatch guard features saved.http` (or `saved.html --status 403`). It prints the
   features scrapewatch looks at: status, header names and values, cookie names, title,
   sizes and short markers. It never prints the page body.
3. Add the rule to `src/scrapewatch/guard/rules/guard-rules.yml` with the fewest signals that
   identify the page, and bump `rules_version`.
4. Add a fixture `tests/guard/fixtures/<rule id>.yml` built from those features (markers of
   at most 200 characters, no `body` key). The fixture format is in
   [docs/architecture.md, section 6.4](docs/architecture.md#64-per-rule-tests-and-contributing-a-rule);
   the existing rules are listed in [docs/guard-rules.md](docs/guard-rules.md).
5. Run `scrapewatch rules test` (or `uv run pytest tests/guard`). Every rule needs a fixture,
   and the practice-site fixtures (`ok.*.yml`) must stay `ok`.

In the pull request, say which product the signals come from and confirm that no page body
is included.

## What is declined

scrapewatch detects and measures; it never helps a scraper get past a site's defences. Pull
requests that add bypasses, CAPTCHA solving, fingerprint changes, IP or proxy rotation
around blocks, or advice on avoiding detection are closed (docs/decisions.md, D2). So are
fixtures that hold whole pages or personal data.

## Numbers in docs

Every number in the README and docs comes from a committed run under `checks/results/` (see
[checks/README.md](checks/README.md)). If your change moves a number, say which run it comes
from.
