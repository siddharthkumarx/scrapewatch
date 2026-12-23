# Publish checklist

Sections 1 and 2 were done on 2026-11-06, when development moved to this public repository.
Sections 3 and 4 run when the owner says "publish". Section 5 is the 0.2.0 release.

## 1. Public repository with a clean history

- [x] History rewritten with `git filter-repo` before the repository went public: maintainer
  guide at `docs/maintainers.md`, branch `main`, unsigned commits, author identity kept.
- [x] `main` is the only branch and the default branch.
- [ ] Rename the repository to `scrapewatch` if it still has its working name (owner,
  Settings → General); GitHub redirects the old URLs.
- [ ] Protect `main` once the build is stable (require CI, no force-push).
- [x] Before the release: `git log --format=%B | grep -i -E "generated (with|by)|co-authored-by"`
  returns nothing, and `gitleaks git` returns nothing (2026-12-08, branch `v0.1-finish`).

## 2. Workflows

- [x] `full.yml`: runs on push to `main`, on pull requests and on demand.
- [x] `ci.yml`: the fast check on every push and pull request.
- [x] `checks.yml`: runs on `main` and the named release branch only; forks cannot commit
  results (checks/README.md).
- [x] `release.yml`: checks the tag against the version, `twine check --strict`, the wheel in a
  clean venv, a draft release with the CHANGELOG section; tested with `v0.1.0-rc1`
  (build-progress item 25). `checks.yml` also runs on the release branch `v0.1-finish`.

## 3. PyPI Trusted Publishing

- [x] Owner creates the PyPI project `scrapewatch` (or a pending publisher) and adds a
  Trusted Publisher: owner `siddharthkumarx`, repo `scrapewatch`, workflow `release.yml`,
  environment `pypi`.
- [x] GitHub: create the `pypi` environment with required reviewers = owner.
- [x] Set the repository variable `PYPI_PUBLISH=true`.
- [x] Tag `v0.1.0` on `main`, push the tag, approve the `publish` job, verify
  `pip install scrapewatch==0.1.0` in a clean venv and `scrapewatch --version`.
- [x] Publish the draft GitHub release with the changelog section.

## 4. After publish

- [x] README badges (PyPI version, CI) added; docs/benchmarks.md links verified.
- [ ] Open the first contributor issues from docs/readme-plan.md.

## 5. Release 0.2.0 (owner, from the laptop)

Prepared on branch `last-pass-1213` (13 December 2026): `_version.py` says 0.2.0, the
CHANGELOG heading reads `## 0.2.0 (unreleased)`, and the README's install section has a
paragraph that starts "**Until 0.2.0 is on PyPI.**". The wheel and the sdist built,
passed `twine check --strict` and installed in clean venvs (`scrapewatch, version 0.2.0`, guard
rules 2026.12.4, 40 rules).

- [ ] The history is clean first (docs/maintainers-leak-cleanup.md), and `main` holds this
  branch.
- [ ] Date the release and drop the pre-release note; review the diff; commit; push; wait for
  CI on `main`:

  ```bash
  uv run python scripts/release_check.py 0.2.0 --prepare "$(date -u +%F)"
  git diff
  git commit -s -am "release: 0.2.0" && git push origin main
  ```

- [ ] Tag and push the tag (release.yml checks the tag, the dated heading and the README,
  builds, runs `twine check --strict`, installs the wheel in a clean venv and drafts the
  release):

  ```bash
  git tag -a v0.2.0 -m "scrapewatch 0.2.0" && git push origin v0.2.0
  ```

- [ ] Approve the `publish` job (environment `pypi`), then in a clean venv:
  `pip install scrapewatch==0.2.0` and `scrapewatch --version` gives
  `scrapewatch, version 0.2.0`.
- [ ] Publish the draft GitHub release.

## 6. Release 0.3.0 (owner, from the laptop)

Prepared on branch `ok-truth-1223` (23 December 2026): `_version.py` and `CITATION.cff` say
0.3.0, the CHANGELOG heading reads `## 0.3.0 (unreleased)`, and the README's install section
has a paragraph that starts "**Until 0.3.0 is on PyPI.**". `scripts/release_check.py 0.3.0`
names exactly these three things as missing: the date in the heading, the date in
`CITATION.cff`, and the paragraph. In a copy of the tree, `--prepare` left it "ready to tag
0.3.0". The wheel and the sdist built and installed in empty environments on Python 3.11,
3.12, 3.13 and 3.14 (`scrapewatch, version 0.3.0`, guard rules 2026.12.5, 55 rules), and
both passed `twine check --strict`.

The rules of 0.3.0 have not been through a battle run. Every battle number in the README was
measured with the rules of 0.2.0, and the README says so. A run before the tag is the
owner's choice; nothing below needs one.

- [ ] Read docs/reviews/ok-truth-1223.md ("Decisions for Siddharth") and merge the branch:

  ```bash
  git checkout main && git pull --ff-only origin main
  git merge --no-ff origin/ok-truth-1223 && git push origin main
  ```

- [ ] Wait for CI on `main`. Then date the release, review the diff, commit, push, and wait
  for CI again:

  ```bash
  uv run python scripts/release_check.py 0.3.0 --prepare "$(date -u +%F)"
  git diff
  git commit -s -am "release: 0.3.0" && git push origin main
  ```

- [ ] Tag and push the tag (release.yml checks the tag, the dated heading, the README and
  the citation file, builds, runs `twine check --strict`, installs the wheel in a clean venv
  and drafts the release):

  ```bash
  git tag -a v0.3.0 -m "scrapewatch 0.3.0" && git push origin v0.3.0
  ```

- [ ] Approve the `publish` job (environment `pypi`), then in a clean venv:
  `pip install scrapewatch==0.3.0` and `scrapewatch --version` gives
  `scrapewatch, version 0.3.0`.
- [ ] Publish the draft GitHub release.
