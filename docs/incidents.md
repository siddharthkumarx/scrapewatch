# Incidents

Anything that went wrong while building or running scrapewatch: a flaky test, a wrong
assumption in the architecture, a CI outage, a benchmark that had to be rerun, a site that
started answering differently. One entry per incident, newest first. Keep it factual; this
file becomes public.

## Template

```
## YYYY-MM-DD — short title

- Item: build-progress item N (or "runtime", "CI", "benchmark")
- Symptom: what was observed, with the command or the result path
- Cause: what was actually wrong
- Fix: commit(s) and what changed; doc updated? (architecture §, decisions D)
- Prevention: test added, check added, or "none possible because ..."
- Minutes spent (Actions): N, if a workflow ran
```

## Entries

## 2026-12-08 — The release tag could not be pushed from the build session

- Item: build-progress item 25 (release.yml dry run)
- Symptom: `git push origin v0.1.0-rc1` was refused with HTTP 403 by the session's git
  access, which allows pushes to the working branch only; the GitHub API path for tags was
  refused too. release.yml was therefore not run on a tag from the session.
- Cause: the build session's GitHub access is limited to branch pushes by design.
- Fix: none in the repository. Every step of release.yml was run locally instead (wheel and
  sdist build, `twine check --strict`, the wheel in a clean venv printing
  `scrapewatch, version 0.1.0rc1`, the release notes from the CHANGELOG). The owner pushes the
  rc tag (docs/maintainers.md, "Continue here").
- Prevention: none possible from the session; the owner pushes release tags.

## 2026-12-08 — Chromium's apt dependencies took 13 minutes on the checks runner

- Item: build-progress item 25 (December benchmark)
- Symptom: in checks.yml run 48083766552, `playwright install --with-deps chromium` ran from
  14:38 to 14:51 UTC (18 seconds on 2026-11-07); the 30-minute job limit came close.
- Cause: a slow apt mirror on the runner.
- Fix: checks.yml downloads Chromium on its own, then installs the apt dependencies in a step
  capped at 8 minutes that may fail (ubuntu-latest has most of them); job limit 45 minutes.
- Prevention: the cap.
- Minutes spent (Actions): one checks.yml run, 17 minutes.

## 2026-12-08 — Two pushes went red on the new public-words test

- Item: build-progress item 25 (real-data rule)
- Symptom: ci.yml failed on e0c7b0c and f0b3561: `tests/test_public_words.py` found banned
  words in docs/decisions.md (the new D24 itself quoted them).
- Cause: D24 was written after the test was last run locally, and the commit went out
  without a fresh local run.
- Fix: 2fedadb rewords D24; e4b2f82 fixes the same slip in a build-progress note.
- Prevention: run `uv run pytest tests/test_public_words.py` after every docs edit; it takes
  under 2 seconds.

## 2026-12-08 — `scrapewatch check` printed the summary path twice

- Item: runtime (CLI), found in the log of `checks/results/2026-12-08-benchmark/`
- Symptom: with `--report run-4.html --json run-4.json`, the output listed
  `summary: .../run-4.json` twice.
- Cause: `--report` writes a summary beside the report and listed it; `--json` named the
  same file and listed it again.
- Fix: 9d6fe88 lists each path once; test `test_summary_listed_once_when_json_is_beside_the_report`.
- Prevention: the test.

## 2026-12-08 — New advisories for filelock 4.2.9 in the lock file

- Item: build-progress item 25 (pip-audit before the release)
- Symptom: pip-audit reported 30 advisories for filelock 4.2.9, fixed in 4.3.0.
- Cause: a transitive dependency (Scrapy via tldextract, and pip-audit) locked before the fix.
- Fix: `uv lock --upgrade-package filelock` (4.3.3 on Python 3.11+; Python 3.10 resolves 4.1.0,
  the newest release that supports it, which pip-audit on 3.12 does not check).
- Prevention: the pip-audit job in full.yml.

## 2026-11-07 — The benchmark request was not turned off and ran again

- Item: build-progress item 24 (checks workflow)
- Symptom: checks.yml run 42390064177 on 3c56f40 ran the whole benchmark again and failed at
  "Commit results" (`rejected ... fetch first`), because 4a04868 had reached main meanwhile.
  Nothing was committed; the results of run 42389357861 (55243c9) are unchanged.
- Cause: the edit meant to set `enabled: false` replaced the first `enabled: true` in the file,
  which was in the header comment, so 3c56f40 left the request enabled and garbled the comment.
- Fix: the next commit sets `enabled: false` on the setting line and restores the comment.
- Prevention: edit the `enabled:` line itself (a whole-line match), and read the file back
  before pushing a change to checks/request.yml.
- Minutes spent (Actions): one checks.yml run (about 6 minutes).

## 2026-11-07 — Benchmark found guard false positives on shop pages

- Item: build-progress item 24 (benchmark), found in a local trial run before the committed one
- Symptom: Playwright loads of the three Shopify home pages had non-ok document labels:
  `empty` (an ad-tech pixel frame and a consent frame under 2,048 bytes), `redirect` (Shop
  Pay's login-callback frame, matched by the login path rule), `error` (a payment frame that
  failed) and, on one store's main page, `captcha` (marker `h-captcha` with little visible
  text).
- Cause: two gaps. (1) Playwright reports an iframe's navigation with resource type
  `document`, so frames were judged and counted as pages. (2) The shop page has more than
  64 KiB of inline script and style in `<head>`; the guard's window ended there (inside an
  unclosed `<script>`), so "less than 1,500 characters of text" held for a normal page, and
  the marker came from hCaptcha's config for its forms.
- Fix: iframe documents map to `other` (architecture 3.5); `Features.window_truncated` stops
  text-length and text-density signals when the window was cut (architecture 6.1, 6.3); visible
  text also drops a script, style or comment the window cut before its closing tag.
- Prevention: `tests/integrations/test_playwright.py::test_iframe_documents_are_not_pages`,
  `tests/guard/test_classify.py::test_little_text_in_a_cut_window_is_not_an_interstitial` and
  the fixture `tests/guard/fixtures/hcaptcha.large_page_ok.yml`. The committed benchmark run
  lists any remaining non-ok label (`guard_non_ok` in its results.json).
- Minutes spent (Actions): none (local trial run).

## 2026-11-07 — Crawlee's Playwright crawler could not start Chromium on CI

- Item: build-progress item 20 (CI)
- Symptom: the crawlee extras job of full.yml run 42364705224 failed
  `test_playwright_crawler` with no events; the log shows Chromium's "No usable sandbox!".
- Cause: Crawlee launches Chromium with its sandbox on (plain Playwright leaves it off), and
  GitHub's Ubuntu runners block the unprivileged user namespaces it needs. The test turned the
  sandbox off only when running as root, which covered the local sandbox but not CI.
- Fix: the test always passes `chromium_sandbox=False`.
- Prevention: none possible locally (the container runs as root); the extras job is the check.
- Minutes spent (Actions): one full.yml run.

## 2026-11-07 — mypy red on CI after the Crawlee adapter

- Item: build-progress item 20 (CI)
- Symptom: ci.yml run 42364557356 and the four matrix jobs of full.yml run 42364557470
  failed in `mypy`: `Untyped decorator makes function "handler" untyped` in
  `tests/integrations/test_crawlee.py`.
- Cause: CI type-checks without the crawlee extra, where Crawlee's router decorator is `Any`;
  locally all extras were installed, so the decorator was typed and mypy passed. The same
  trap was avoided for Scrapy in item 19 but mypy was not re-run without extras here.
- Fix: `# type: ignore[untyped-decorator, unused-ignore]` on the two handlers (green with and
  without extras).
- Prevention: before pushing a change to an integration test, run mypy in both environments
  (`uv sync --group dev --extra httpx` and `--all-extras`); noted in docs/maintainers.md.
- Minutes spent (Actions): one ci.yml and one full.yml run.

## 2026-11-07 — streamed responses closed unread were labelled empty

- Item: build-progress item 16 (found while starting item 17)
- Symptom: an httpx response opened with `client.stream(...)` and closed without reading the
  body was recorded with no body; the guard rule `generic.empty.tiny` matched (`size 0 <
  2048`), so a normal page counted as a bad document. The item 16 test checked bytes, not
  the label.
- Cause: the runtime treated "body not seen" the same as "body empty".
- Fix: a `body_seen` feature (not serialized; default true). Integrations pass
  `meta={"body_seen": False}` when they never read the body, and body-derived signals then
  never match; status, header, cookie, URL and content-type rules still apply. Architecture
  2.1 and 6.1 updated. Size baselines already ignore events with no body bytes.
- Prevention: the httpx streaming test asserts the label; a guard test covers `body_seen`.
- Minutes spent (Actions): 0 (found locally).

## 2026-11-06 — extras tests outside tests/integrations never ran in CI

- Item: build-progress item 12 (CI)
- Symptom: the job list of full.yml run 42264389001 showed every extras job skipping its test
  step; the Parquet reader tests (marked `extras`, in `tests/io/` and `tests/cli/`) are
  skipped in the main matrix, which has no pyarrow, so nothing ran them.
- Cause: the extras jobs only ran `tests/integrations/`, which does not exist before item 16.
- Fix: the extras jobs now run `pytest -m "extras and not live" -k <extra> --no-cov` over the
  whole test tree; exit 5 (nothing selected) still passes.
- Prevention: a test that needs an extra must be marked `extras` and have the extra's name in
  its id (file or function name); noted in docs/maintainers.md.
- Minutes spent (Actions): 0 extra (found by reading the job list).
