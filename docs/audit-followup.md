# Follow-up of the 11 December 2026 audit

The independent audit of 11 December 2026 read `main` at b776278 and found 3 blockers, 19
majors and 19 minors (verdict: not ready to launch). Branch `last-pass-1213` (13 December
2026) worked through them in the audit's order. This file says, for every finding, what the
branch did and what is left, so that nothing is lost between sessions. It names no battle
site and holds no per-site value; the audit's full text stays in the private vault.

Status words: **fixed** (code or text changed, with a test where code changed), **partly**
(the part named is done, the rest is listed), **left** (not started; the next step is given),
**decided** (looked at and deliberately left as it is; the reason is given), **owner** (only
the owner can do it, from the laptop or the GitHub settings).

Branch `ok-truth-1223` (23 December 2026) went through the points that need no live run:
W-05, W-07, W-10, W-20, W-24 to W-27, W-29, W-31, W-33 and W-34. No battle run was made and
no published number was changed by hand; where a file in `proof/` changed, its own script
wrote it from the committed run files.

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
| W-05 | decided | The 429 share (122 of 360) and the catch rate without them (136 of 238, 57.1%) stand beside the headline, from `proof/splits/`, in every run. Decided on 23 December 2026 (branch `ok-truth-1223`): the headline keeps counting 429 responses. A 429 is a problem page a scraper must not take for data, and a headline with another base could not be compared with any published run. | Nothing. If the owner wants a headline without 429, it is one line in `battle/metrics.py` and a new series in `proof/`, not a change to the published one. |
| W-06 | fixed | The README says "a label of the right kind", that any refusal label counts for a refusal, and quotes the exact-label agreement per family (captcha 32 of 71, challenge 22 of 28, block 23 of 26, rate limit 121 of 122). | — |
| W-07 | partly | The README and docs/battle.md say that the newest rates partly measure the pages the rules were fixed on. Since 23 December 2026 the rule for which pages count as unseen is code (`battle/unseen.py`, tests in `tests/battle_suite/test_metrics.py`): no earlier stored run read the site, the labels are the run's own, and a truth from review is signed. Every run file from the next run on has an `unseen` part with its own rates and intervals, and the README prints it beside the headline when it holds pages. The review queue and the pair files no longer show the guard's label or rule; a label takes `by` and `at`, and unsigned labels are counted in the run file. | The next live run, which is the owner's: with the present list every site has been read before, so its `unseen` part will hold only sites that never answered until then. New sites have to be added to the list before a run can publish an unseen rate; the labels in the vault are not signed yet. |
| W-08 | partly | docs/battle.md calls the browser read "another engine from the same runner", not independent, and says that the battle's marker lists name the same widgets and scripts as the rules. | A truth source that shares no strings with the rules: hand labels on a random draw of scored pages, drawn before the guard's label is shown. |
| W-09 | partly | docs/battle.md calls the tiers strata, kinds of site, and says that difficulty followed the status class. | Add the status class as an axis to `proof/` (the splits file already has 2xx and other per run). |
| W-10 | partly, owner | The false-alarm rate on pages with content (1 of 1,532, 0.01–0.37%) stands beside the headline, and the README says that no product, article or detail page is read. Decided on 23 December 2026: not added without the owner. A fifth page per site is 1,000 more requests a week to sites that did not ask for them, and finding a detail page needs a new survey of every site. | Owner: say yes to a fifth page role and a survey run. Until then the factory (`tests/factory/`) is the only place where product and article pages are judged, and its numbers are not battle numbers. |
| W-11 | fixed | Rules 2026.12.4: every other 4xx `error_page` (404 and 410 stay `ok`), 451 and 999 `block`, every 5xx `error_page`; a run of nothing but such answers is held. Tests: `tests/guard/test_error_status_and_name_cases.py`. | — |
| W-12 | fixed | Final-URL rules need a change of host, port, path (a trailing slash aside) or query, and a keyword the requested URL did not have. | — |
| W-13 | fixed | The soft-404 title rule needs the error as a whole part of the title on a long page; the generic empty-listing sentence must name what a listing holds or be the whole element text. | Three stored reads per run matched the old sentence and cannot be re-scored without the body; the next run shows whether the new groups keep them. |
| W-14 | fixed | Only page encodings are accepted from a charset; a response the guard fails on is labelled `unknown` with the signal `guard failed: <error>`, never `ok`. | The audit suggested `error`; `unknown` was chosen because the page was not read, and a monitoring error already warns the run. `unknown` is not in the blocked share: revisit if a run of only guard failures should hold. |
| W-15 | fixed | Bounded title, comment, script, tag and password patterns; the slowest hostile 64 KiB page measured 6.2 ms, and a test holds each under 0.25 s. | — |
| W-16 | fixed | The README says `--promote-to` publishes on pass or warn, and `--hold-on-warn` publishes on pass only. | Whether warn should publish by default is a product decision for 1.0. |
| W-17 | fixed | A record without a required field is not usable, so a file with no complete record has no usable records and is held (`min_usable_records`); tests in `tests/cli/test_check_snapshot_and_required.py`. | A floor on the usable share without history (such as hold under 50% usable) is not added: it would hold crawls with many duplicates. Decide with the owner. |
| W-18 | fixed | `scrapewatch check --promote-to` checks a copy of the file and publishes that copy. | — |
| W-19 | fixed | The README says 54 responses on 18 distinct URLs, 27 of them on stores, all fine pages, outside the detection paragraph. | — |
| W-20 | decided | The README says what the 200 fixes are (the value, and the currency each price adds). `scrapewatch check` now prints beside the count that the values were cleaned for the check and the file is not changed. Decided on 23 December 2026: the counter keeps filing the currency under `price` until 1.0, because `fixes_by_normalizer` is part of the JSON summary and 0.3.0 changes no key of it. | At 1.0: count the currency under its own name. |
| W-21 | left | — | Pin every `uses:` to a full commit SHA with the tag in a comment, and add `.github/dependabot.yml` for `github-actions` and `pip`. The SHAs must be read from the action repositories, which this session's access did not reach. |
| W-22 | left | — | Split `battle.yml`: read sites in jobs with no secret, then load the vault key in a later job that touches no site; `persist-credentials: false` on the vault checkout; one key per tool folder; the secret in an environment limited to `main`. Needs a test run on a `battle-` branch, which starts a full battle: plan it as the weekly run. |

## Minors

| Id | Status | Note |
|---|---|---|
| W-23 | fixed | The README says 40 rules in 0.2.0 and 33 in 0.1.0; a test ties the number to the rules file. |
| W-24 | fixed | The README's battle section states the sites the Terms screen left out (417 for the present list) beside the rates and names the selection: every rate describes sites that do not forbid automated access. The sentence is written by `scripts/visuals/battle_visual.py` from `sites.skipped_by_terms` of the newest run. The page count derived from it (three pages a site, a guess) is no longer written to a run file; the published files keep theirs. |
| W-25 | partly | From the next run on a run file carries `run.revisions`: one entry per computation with its time and the label set used (count, hash, unsigned). A recomputed file shows a second entry, and a changed label set shows in it (`battle/metrics.py`, test `test_a_run_file_says_how_often_and_with_which_labels_it_was_computed`). `proof/README.md` and docs/battle.md say so. Left as they are: the published run files (no number in `proof/` is changed by hand), and the committed `proof/rescored/` files, which were not made again because the vault's labels have changed since 10 December. | Owner, with the vault: re-score once the labels are settled; the new files then carry their label set. |
| W-26 | fixed | The public disagreements issue groups by kind, truth, label and rule only, and adds groups of fewer than five pages up in one line (`battle/issue.py`, `MIN_CELL`). Tier, category, page role and vendor are gone from it. |
| W-27 | fixed | `proof/README.md` gives the false-alarm rate with its 95% interval in both tables (it said "at most"), as the README does. The file was written again by `scripts/visuals/proof.py` from the committed run files: the counts are the same, the lower bound is new. The trend picture still draws the upper bound and says so. |
| W-28 | fixed | The README says the runs so far were started by hand. The scheduled run of 13 December did not start (no `battle.yml` run that day as of 10:00 UTC): check the workflow's schedule and the repository's Actions settings. |
| W-29 | fixed | An email address in a stored URL (path, query or fragment, written with `@` or `%40`) is replaced by `[email]` since 0.3.0 (`redact_url`, tests in `tests/test_redact.py`); `logo@2x.png` and the like stay. The key of the conditional-request cache keeps the address, so two URLs stay two pages. Decided: a phone number is not redacted, because nothing tells it from a product number; the README says so. |
| W-30 | fixed | The quick start prints `w.verdict.status.value`. |
| W-31 | decided | The README and the command's own output say that `scrapewatch check` cleans for the check and publishes the file as written. Decided on 23 December 2026: no option to write cleaned records in 0.3.0. The gate publishes the bytes it checked; a second, rewritten file would be bytes no check has read. | If wanted later: write the cleaned records, check that file, publish it. |
| W-32 | fixed | The sdist takes root files only and leaves the battle tests out; no `.gitkeep` in the wheel or the sdist. |
| W-33 | decided | `requires-python` is `>=3.11` in `pyproject.toml` and in `uv.lock` (a test in `tests/test_packaging.py` keeps them equal). The lock is resolved for 3.11.5 and later only (`[tool.uv] environments`, with its reason: older 3.11 patch releases can only take a soupsieve with open advisories). Decided on 23 December 2026: it stays. Raising `requires-python` would shut out users on 3.11.0 to 3.11.4 for a development dependency. |
| W-34 | fixed | The README has no coverage badge any more, so no typed number can go stale; a test keeps it so (`tests/test_packaging.py`). The suite measures 95% on this branch; CI fails under 88%. Decision D26 in docs/decisions.md says the badge is gone. |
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
- `tests/` in the sdist held tests that read repository files (`docs/`, `recipes/`,
  `scripts/`). Fixed on 23 December 2026: those files are left out of the sdist, three
  single tests skip themselves there, and the shipped tests pass from an unpacked sdist.
