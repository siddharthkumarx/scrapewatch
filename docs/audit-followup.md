# Follow-up of the 11 December 2026 audit

The independent audit of 11 December 2026 read `main` at b776278 and found 3 blockers, 19
majors and 19 minors (verdict: not ready to launch). Branch `last-pass-1213` (13 December
2026) worked through them in the audit's order. This file says, for every finding, what the
branch did and what is left, so that nothing is lost between sessions. It names no battle
site and holds no per-site value; the audit's full text stays in the private vault.

Status words: **fixed** (code or text changed, with a test where code changed), **partly**
(the part named is done, the rest is listed), **left** (not started; the next step is given),
**owner** (only the owner can do it, from the laptop or the GitHub settings).

## Blockers

| Id | Status | What was done | What is left |
|---|---|---|---|
| W-03 | partly, owner | No tracked file names a battle site or holds a per-site value (fixtures carry made-up values; `docs/battle.md` describes sites by category). `python -m battle.leaks --history` scans every blob, path and message the history can reach; `--replacements` writes the filter-repo lines outside the repository. `docs/maintainers-leak-cleanup.md` gives the exact laptop steps, rehearsed on a copy, and recommends re-creating the repository. | The owner runs the cleanup (path B: re-create; path A: force push and a GitHub Support request). After it, add `battle.leaks --history` to CI; before it, that step would fail on the old commits. |
| W-01 | fixed | Rules 2026.12.3: vendor groups at 200 and 202 for Cloudflare, Akamai, DataDome, HUMAN, Imperva and a new `f5.block`, with the audit's seven pages as tests and long normal pages held `ok`. The README headline promises labels and vendors, not catches of refusals that look like success, and shows the 2xx catch rate (19 of 119) beside the rest. | A catch rate for 2xx refusals comes only from a run the rules were not written from: the stored runs met no vendor refusal page with a success status. |
| W-02 | partly, owner | 0.2.0 prepared: CHANGELOG section "unreleased" with this branch's changes, `scripts/release_check.py` (dated heading, no "Until 0.2.0 is on PyPI." paragraph) run by `release.yml` on the tag; the README says which claims hold for 0.1.0 and which for 0.2.0. Wheel and sdist built, passed `twine check --strict` and installed in clean venvs. New battle run files record `0.2.0+g<commit>`. | The owner tags `v0.2.0` after the history cleanup (`docs/publish-checklist.md` section 5). The committed run files keep the bare `0.1.0` they were written with. |

## Majors

| Id | Status | What was done | What is left |
|---|---|---|---|
| W-04 | fixed | `battle.splits` and `proof/splits/`: the five-line status-only check beside the guard (240 of 360, 66.7%, and 5 false alarms, against 258 and 1), in the README and docs/battle.md. | — |
| W-05 | partly | The 429 share (122 of 360) and the catch rate without them (136 of 238, 57.1%) stand beside the headline. | The headline rate itself still counts 429 responses, whose truth is their own status code. Changing it changes `battle/metrics.py` scoring and every published number: decide before the next run. |
| W-06 | fixed | The README says "a label of the right kind", that any refusal label counts for a refusal, and quotes the exact-label agreement per family (captcha 32 of 71, challenge 22 of 28, block 23 of 26, rate limit 121 of 122). | — |
| W-07 | partly | The README and docs/battle.md say that the newest rates partly measure the pages the rules were fixed on, until the next weekly run. | Freeze rules and truth table, run on sites never used for tuning and publish that run as the headline. Hide the guard's label in the review queue; record who labelled each page and when the owner agreed. |
| W-08 | partly | docs/battle.md calls the browser read "another engine from the same runner", not independent, and says that the battle's marker lists name the same widgets and scripts as the rules. | A truth source that shares no strings with the rules: hand labels on a random draw of scored pages, drawn before the guard's label is shown. |
| W-09 | partly | docs/battle.md calls the tiers strata, kinds of site, and says that difficulty followed the status class. | Add the status class as an axis to `proof/` (the splits file already has 2xx and other per run). |
| W-10 | partly | The false-alarm rate on pages with content (1 of 1,532, 0.01–0.37%) stands beside the headline. | Add product, article and detail pages to the battle plan. |
| W-11 | fixed | Rules 2026.12.4: every other 4xx `error_page` (404 and 410 stay `ok`), 451 and 999 `block`, every 5xx `error_page`; a run of nothing but such answers is held. Tests: `tests/guard/test_error_status_and_name_cases.py`. | — |
| W-12 | fixed | Final-URL rules need a change of host, port, path (a trailing slash aside) or query, and a keyword the requested URL did not have. | — |
| W-13 | fixed | The soft-404 title rule needs the error as a whole part of the title on a long page; the generic empty-listing sentence must name what a listing holds or be the whole element text. | Three stored reads per run matched the old sentence and cannot be re-scored without the body; the next run shows whether the new groups keep them. |
| W-14 | fixed | Only page encodings are accepted from a charset; a response the guard fails on is labelled `unknown` with the signal `guard failed: <error>`, never `ok`. | The audit suggested `error`; `unknown` was chosen because the page was not read, and a monitoring error already warns the run. `unknown` is not in the blocked share: revisit if a run of only guard failures should hold. |
| W-15 | fixed | Bounded title, comment, script, tag and password patterns; the slowest hostile 64 KiB page measured 6.2 ms, and a test holds each under 0.25 s. | — |
| W-16 | fixed | The README says `--promote-to` publishes on pass or warn, and `--hold-on-warn` publishes on pass only. | Whether warn should publish by default is a product decision for 1.0. |
| W-17 | fixed | A record without a required field is not usable, so a file with no complete record has no usable records and is held (`min_usable_records`); tests in `tests/cli/test_check_snapshot_and_required.py`. | A floor on the usable share without history (such as hold under 50% usable) is not added: it would hold crawls with many duplicates. Decide with the owner. |
| W-18 | fixed | `scrapewatch check --promote-to` checks a copy of the file and publishes that copy. | — |
| W-19 | fixed | The README says 54 responses on 18 distinct URLs, 27 of them on stores, all fine pages, outside the detection paragraph. | — |
| W-20 | partly | The README says what the 200 fixes are (the value, and the currency each price adds). | The counter still files the currency under `price`; count it under its own name before 1.0 (changes `fixes_by_normalizer`). |
| W-21 | left | — | Pin every `uses:` to a full commit SHA with the tag in a comment, and add `.github/dependabot.yml` for `github-actions` and `pip`. The SHAs must be read from the action repositories, which this session's access did not reach. |
| W-22 | left | — | Split `battle.yml`: read sites in jobs with no secret, then load the vault key in a later job that touches no site; `persist-credentials: false` on the vault checkout; one key per tool folder; the secret in an environment limited to `main`. Needs a test run on a `battle-` branch, which starts a full battle: plan it as the weekly run. |

## Minors

| Id | Status | Note |
|---|---|---|
| W-23 | fixed | The README says 40 rules in 0.2.0 and 33 in 0.1.0; a test ties the number to the rules file. |
| W-24 | left | State the sites skipped by the Terms screen next to the headline and name the selection effect; drop the page count derived from it. |
| W-25 | left | Version the metrics file on each recompute and say in `proof/` when labels changed a published run. The committed `proof/rescored/` files were not regenerated: the vault's labels have changed since 10 December, so a re-score now differs for that reason alone. |
| W-26 | left | Group the public disagreements issue by label and rule only, or hide cells under 5. |
| W-27 | partly | The README writes "95% interval 0.01–0.24%"; the re-scored table in `proof/README.md` still says "at most". |
| W-28 | fixed | The README says the runs so far were started by hand. The scheduled run of 13 December did not start (no `battle.yml` run that day as of 10:00 UTC): check the workflow's schedule and the repository's Actions settings. |
| W-29 | fixed | The README says which URL parts are redacted and that an email address or phone number in a URL is stored. Redacting them is left. |
| W-30 | fixed | The quick start prints `w.verdict.status.value`. |
| W-31 | fixed | The README says `scrapewatch check` reports the fixes and publishes the file as written; an option to write cleaned records is left. |
| W-32 | fixed | The sdist takes root files only and leaves the battle tests out; no `.gitkeep` in the wheel or the sdist. |
| W-33 | left | `requires-python` is `>=3.11`, the lock `>=3.11.5`: make them agree (raising `requires-python` changes the PyPI metadata). |
| W-34 | left | The coverage badge is typed (98.8%; the suite measures about 95% with the new tests): generate it from the coverage report or drop the number. |
| W-35 | left | Extend the public-word check to file paths and `checks/`, or rename the folder and keys. |
| W-36 | left | Rewrite `docs/maintainers.md` as a contributor guide and move the planning files out of the public tree. |
| W-37 | fixed | `release.yml` sets permissions per job: the build job can draft the release, only the publish job can ask for a token. |
| W-38 | left | Pass `github.ref_name` and step outputs through `env:` and quote them in `battle.yml`, `checks.yml` and `ci.yml`. |
| W-39 | left | Dependabot for pip and Actions (with W-21); a scheduled `pip-audit`. |
| W-40 | left | Take a stale gate lock over by an atomic rename, or re-read the owner after creating it. |
| W-41 | left | A run that recorded nothing passes; `warn` on an empty run. |

## Found on the way

- The vault's labels changed after 10 December: re-scoring a stored run now gives other
  numbers than the committed `proof/rescored/` files (such as 273 of 360 instead of 273
  of 363), with the code of `guard-fix-2` as well as this branch's. Re-score once the labels
  are settled, and record the label set used (W-25).
- `tests/` in the sdist still holds tests that read repository files (`docs/`, `recipes/`);
  they are skipped or fail from an unpacked sdist. Ship only the tests that run there, or
  none.
