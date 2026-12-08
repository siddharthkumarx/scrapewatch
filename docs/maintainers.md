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

State (2026-12-08): items 1 to 28 are built on branch `v0.1-finish`; item 26 (README)
waits for the owner's approval; version `0.1.0`; nothing is on PyPI. The next step is the
publish, which only the owner can start: the build session cannot push tags (its GitHub
access is limited to branch pushes; docs/incidents.md, 2026-12-08), and PyPI and the
repository settings need the owner's accounts.

### What the owner does, in order

1. Review `v0.1-finish`, then fast-forward `main`:
   `git fetch origin && git checkout main && git merge --ff-only origin/v0.1-finish && git push origin main`.
2. Release-candidate dry run (draft pre-release, nothing published):
   `git tag -a v0.1.0-rc1 fae6e73 -m "scrapewatch 0.1.0rc1: first release candidate (draft release, not on PyPI)"`
   and `git push origin v0.1.0-rc1`. fae6e73 is the last commit with version `0.1.0rc1`.
   Check that the `release` workflow is green and that the draft pre-release
   "scrapewatch 0.1.0rc1" has the wheel, the sdist and the CHANGELOG section. Delete the
   draft afterwards if you like; keep the tag.
3. PyPI Trusted Publishing, as for scrapeplanner: on pypi.org, *Your account → Publishing →
   Add a new pending publisher*: PyPI project name `scrapewatch`, owner `siddharthkumarx`,
   repository `scrapewatch`, workflow name `release.yml`, environment name `pypi`. No token
   is created or stored anywhere.
4. GitHub, *Settings → Environments → New environment* `pypi`, with yourself as required
   reviewer (the publish job then waits for your approval).
5. GitHub, *Settings → Secrets and variables → Actions → Variables*: new repository variable
   `PYPI_PUBLISH` = `true` (release.yml's `publish` job runs only with it).
6. Tag and push the release on the `main` commit the session prepared (the tag was made in
   the session but could not be pushed, so make it again):
   `git tag -a v0.1.0 <final v0.1-finish commit> -m "scrapewatch 0.1.0"` and
   `git push origin v0.1.0`. release.yml checks that the tag matches the version, builds,
   runs `twine check`, installs the wheel in a clean venv, drafts the GitHub release, and the
   `publish` job uploads to PyPI after your approval in the `pypi` environment.
7. Check: `pip install scrapewatch==0.1.0` in a clean venv, `scrapewatch --version` prints
   `scrapewatch, version 0.1.0`, and https://pypi.org/project/scrapewatch/ shows the README
   with its images (pinned to the `v0.1.0` tag, D27). Then publish the draft GitHub release.
8. Repository settings from docs/repo-settings.md: About, website, topics, social preview
   (`assets/social-preview.png`), private vulnerability reporting.

### What the next session does after the publish

- Add the PyPI version badge to the README (only now: never a broken badge), point the
  website in docs/repo-settings.md at PyPI, tick docs/publish-checklist.md sections 3 and 4,
  and start `0.1.1.dev0` with an `Unreleased` section in the CHANGELOG.
- If the release date differs from 2026-12-08, correct it in CHANGELOG.md and CITATION.cff
  in the same commit.
- Open the first contributor issues (docs/readme-plan.md, "Launch notes").

### Notes for any session

- The real-data rule is permanent (D24): every public number comes from a committed run,
  and `tests/test_public_words.py` must pass after every docs edit.
- New numbers: a new `id` in `checks/request.yml` (enabled true), push the working branch,
  wait for the `checks` workflow, pull, set `enabled: false`. Then
  `uv sync --group dev --group visual --all-extras`, set `RUN` in `scripts/visuals/build.py`,
  `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium uv run python scripts/visuals/build.py`, update
  README.md, docs/benchmarks.md and recipes/README.md from the new files, and check the
  visuals at 390 px, 1280 px and on a #0D1117 page (docs/maintainers.md, canvas rule).
- Local gate: `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run
  pytest -m "not live"` (ruff also formats the Python blocks in Markdown files). Export
  `UV_SYSTEM_CERTS=1` and unset `UV_NATIVE_TLS`. Browser tests locally:
  `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium`.
- Confirm CI from the shell: `curl -s "https://api.github.com/repos/siddharthkumarx/scrapewatch/actions/runs?head_sha=$(git rev-parse HEAD)"`.
- `tests/conftest.py` runs every test in its own temporary directory and clears
  `SCRAPEWATCH_*` variables. Tests that need an extra are marked `extras` and carry the
  extra's name in their id (the reduced-motion render of the visuals is `playwright-*`).
- Runtime structure (`runtime.py`): response hooks `guard` then `cost`, record hook
  `checks`; each hook fails open (counted in `monitor_errors`). `finish()` order: flush,
  aggregate, cost, status, verdict (fails closed), overhead, report, store, alerts, prune,
  close.
