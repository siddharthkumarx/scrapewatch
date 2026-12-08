# Maintainer guide — scrapewatch

You are building `scrapewatch` item by item from docs/build-progress.md. The architecture
contract is docs/architecture.md; the reasons are docs/decisions.md. Do not redesign; if the
contract is wrong, change the doc and the code in the same commit and say why.

## Goal

An open-source Python library and CLI (MIT, PyPI) that is the health and cost monitor for any
scraper: response guard (block, captcha, consent, login, rate-limit, empty shell, bad
redirect, error page with 200), data checks against schema and history with a pass/warn/hold
verdict, a publish gate that keeps the last good output live, fix-or-flag cleaning, a cost
meter (cost per usable record and waste), an opt-in waste cutter, static HTML reports, alerts,
and integrations for httpx, requests, Playwright, Scrapy and Crawlee, plus a framework-free
CLI. Production-grade, adoptable in 5 minutes, every number in docs from a committed run.

## Hard rules

- Detection and measurement only. No anti-bot bypass, no CAPTCHA solving, never switch IPs
  or proxies because of a block (the proxy label is recorded for cost only), no advice on
  evasion anywhere (code, rules, docs, comments, commit messages).
- No personal data. No telemetry or phoning home of any kind.
- This repository is public: every push is visible at once. Never commit private notes
  (`docs/private/` is git-ignored), credentials or tokens.
- Never use large marketplaces or login-protected sites (Amazon, Walmart, eBay, Etsy,
  LinkedIn, Indeed, Glassdoor, Zillow, Google) in recipes, fixtures, benchmarks or docs.
  Allowed: books.toscrape.com, quotes.toscrape.com, webscraper.io test sites,
  scrapethissite.com, a few independent Shopify stores, open-data and docs sites.
- Guard fixtures store features only (headers, cookie names, title, markers ≤ 200 chars),
  never full pages. No copied code from surveyed projects; respect licences.
- Monitoring never crashes or slows the user's scraper (hooks fail open and count their own
  errors). The publish gate fails closed.
- No bodies stored; cookies as names only; secret-looking headers and query values redacted.
- Every number in README or docs comes from a committed `checks/results/<id>/` run or the
  perf test log, cited by path.

## Git rules

- Identity (already set in this clone; set again in a fresh clone):
  `git config user.name "Siddharth Kumar"` and
  `git config user.email 273157498+siddharthkumarx@users.noreply.github.com`.
- `git config core.hooksPath .githooks` once per clone. Commit with `git commit -s`.
- Commit messages: a subject (≤ 72 chars), a body, and no trailers except `Signed-off-by`.
  No "Generated with" footers and no other authorship lines.
  `scripts/commit_policy.py` enforces this locally and in CI.
- Branch: the one the owner names for the work (v0.1 was finished on `v0.1-finish`); never
  push to `main` (the owner fast-forwards it after review), never open a pull request, never
  force-push. Also `git config commit.gpgsign false` and `git config tag.gpgsign false`:
  commits and tags are unsigned.
- No "Co-Authored-By", no tool or model names, no session links in commits, tags, release
  notes or files.
- Small, meaningful commits, one item or sub-step each.

## Canvas rule for every visual

The README visuals (docs/images/, assets/) follow one look, checked by
`tests/test_visuals.py`:

- The outermost canvas is **#F3F8F7**: never pure white, never dark, never transparent with
  dark text. Every PNG has it on all four edges; every SVG starts with a full-size rect in it.
- Cards #FFFFFF with border #E2EAE8 and radius 14. Headings #0B1416, body #3D4B49, muted
  #5F716E, accent #0B7468, good #0E8A7D, change #D98E14 (good and change only for marks and
  tints, never for text, which must reach 4.5:1).
- Text in Plus Jakarta Sans, code in IBM Plex Mono, both embedded as subsets; no external
  fonts or scripts.
- In a 1000-px viewBox, headings at least 36 px and text at least 30 px, contrast at least
  4.5:1 (every text carries `data-bg`).
- Motion: CSS only, one 6 to 10 s loop, the last frame held 2 s; under reduced motion the
  final frame shows (the default style is the final frame).
- Every number and line comes from a committed run (`scripts/visuals/build.py` reads only
  `checks/results/<id>/`). Check each visual at 390 px and 1280 px and on a GitHub-dark
  (#0D1117) page before committing.

## Commands

```bash
# setup (Python 3.12 is the CI version)
uv sync --python 3.12 --group dev --extra httpx
git config core.hooksPath .githooks

# test, lint, typecheck (all must be green before every commit)
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy

# everything an extra needs (Chromium is pre-installed in the sandbox; do not run
# "playwright install" again there)
uv sync --python 3.12 --group dev --all-extras

# full local matrix (optional: full.yml runs the same on every push to main)
uv python install 3.10 3.11 3.12 3.13
for v in 3.10 3.11 3.12 3.13; do
  uv sync --python $v --group dev --all-extras && uv run --python $v pytest -m "not live" || echo "FAILED $v"
done
uv export --no-emit-project --all-extras --group dev --no-hashes -q > /tmp/requirements.txt
uv run pip-audit --strict --disable-pip --no-deps -r /tmp/requirements.txt
gitleaks git --no-banner .   # install: https://github.com/gitleaks/gitleaks/releases

# a live check (the sandbox cannot reach most sites; run it through GitHub Actions)
#   1. edit checks/request.yml: enabled: true, unique id, question, commands, artifacts
#   2. git commit -s -m "checks: request <id>" && git push -u origin main
#   3. wait for the "checks" workflow, then: git pull origin main
#   4. read checks/results/<id>/{log.txt,meta.json,...}; set enabled: false in the next commit
```

Use `uv run` for everything so the locked environment is used. The `UV_NATIVE_TLS`
variable in this sandbox is deprecated; export `UV_SYSTEM_CERTS=1` if uv warns.

## CI (public repository: Actions run free)

- `ci.yml` on every push and pull request: one job, ubuntu-latest, Python 3.12:
  commit-message policy, ruff, mypy, pytest. Concurrency cancels older runs per branch;
  docs-only pushes (`docs/**`, `**/*.md`, `checks/results/**`) skip it; uv cache enabled.
- `full.yml` on every push to main and on pull requests (docs-only pushes skip it), plus
  workflow_dispatch: 3.10–3.13 matrix, extras jobs (requests, playwright, scrapy, crawlee,
  parquet), gitleaks, pip-audit.
- `checks.yml` on pushes to main that change `checks/request.yml`: runs the request and
  commits results under `checks/results/<id>/`. Free, but every run adds a commit: use it
  only when the run answers a question.
- `release.yml` on `v*` tags: build, twine check, draft GitHub release. PyPI publishing stays
  off (`PYPI_PUBLISH` repo variable unset) until the owner says "publish".

## Working method

1. Open docs/build-progress.md, take the first unticked item, read its A§ references.
2. Write the tests and golden fixtures first, then the implementation, then run the three
   commands above.
3. Replace the stub's `raise NotImplementedError`, raise `fail_under` in pyproject by the
   amount the item says, update docs if a signature changed.
4. Tick the item, commit, push, confirm `ci.yml` and `full.yml` are green on GitHub before the
   next item.
5. Before each milestone: confirm the latest `full.yml` run on main is green (or run the full
   local matrix, pip-audit and gitleaks) and log the result.
6. Record anything that went wrong in docs/incidents.md.

If an item cannot be completed as written, do not shrink it silently: finish what is
possible, write what was left and why in the item's notes, and move on only if the next item
does not depend on it.

## Continue here

Next item: **docs/build-progress.md item 25** (packaging and release workflow, publishing off).
Items 1 to 24 are done and M4 is logged; stop before item 26 (the owner sends the README rules).
Open: A§11.3 mentions `scrapewatch check --events`, which the CLI does not have (item 23 notes);
the 64 KiB guard path is 2% over its p50 budget on the runner (docs/benchmarks.md, section d).
Check that ci.yml and full.yml are green on the last commit of main before starting.

Notes for the next session:

- Local gate: `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run
  pytest -m "not live"`. Export `UV_SYSTEM_CERTS=1` and unset `UV_NATIVE_TLS`. Work with
  `uv sync --python 3.12 --group dev --all-extras`, and run mypy also after
  `uv sync --group dev --extra httpx` (CI's environment) before pushing integration tests.
- Browser tests locally: `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium` (the locked Playwright
  wants a newer browser build than the sandbox has; CI installs its own and never skips).
  Crawlee's Playwright crawler needs Chromium's sandbox off as root (the test does that).
- Confirm CI from the shell: the public API works without auth, e.g.
  `curl -s "https://api.github.com/repos/siddharthkumarx/scrapewatch/actions/runs?head_sha=$(git rev-parse HEAD)"`.
- `tests/conftest.py` runs every test in its own temporary working directory and clears
  `SCRAPEWATCH_*` variables, so default history paths never touch the repository.
- Runtime structure (`runtime.py`): response hooks `guard` then `cost`, record hook `checks`;
  each hook fails open (counted in `monitor_errors`); integrations report their own failures
  through `Watch.monitor_error`. `finish()` order: flush, aggregate (workers), cost, status,
  verdict (fails closed), overhead, report (HTML and summary.json), store, alerts, prune,
  close.
- Guard inputs from integrations: `meta={"body_seen": False}` when the body was never read
  (only status, header, cookie, URL and content-type signals apply); a body may be a prefix
  when `body_bytes` (the full decoded length) is larger (`extract_features(total_bytes=)`).
- `tests/perf/test_overhead.py` (architecture 15) times the hot paths; set
  `SCRAPEWATCH_PERF_OUT=<file>` to keep its numbers as JSON. pytest treats `ResourceWarning` (and unraisable
  exceptions) as errors: a dropped `HistoryStore` closes itself when collected, and
  `tests/conftest.py` closes any history a test left open.
- Tests that need an extra are marked `extras` and carry the extra's name in their id; the
  extras jobs of full.yml run `-m "extras and not live" -k <extra>` without coverage.
- Stop before item 26 (README): the owner sends the README rules first. After M4 (item 24),
  post a five-line status.
