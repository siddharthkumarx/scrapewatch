# Removing the battle's per-site data from the history

For the owner, on the laptop. Written 2026-12-13 for audit finding W-03. Nothing here names a
site: the commands read the private vault for that, and every check prints masked paths only.

## What is exposed

The tree on `last-pass-1213` holds no site name and no per-site value
(`python -m battle.leaks` with the vault: 0 findings). The history does. On every ref of the
public repository:

| What | Where in the history | Commits that added or changed it |
|---|---|---|
| The first battle's site list: 293 sites, 674 host entries, robots and Terms notes | `battle/sites.yaml`, `battle/candidates.yaml` | `4df377ac96ec545ea5143c10e3d14e3491094671`, `5e5c921f05d4780249497dad91797a82160296e2` |
| Per-site labels | `battle/labels.yaml` | `deb898f443ab8d5182ec991af5b776dfdbbc6643`, `8a566baf0441b97b30f98b87632451a684df100f`, `cec5ab0481193dc9e6f3ab692b5f5a3456d92055` |
| 293 per-site result files per run, two runs, and their metrics | `checks/results/battle-2026-12-08/`, `checks/results/battle-2026-12-08-r2/` | `08d6c08073fd4ceec5d9cf403a4eb08446343071`, `8c04e03adf673dd65e8f6ffd9bd2919b966006cf`, `8a566baf0441b97b30f98b87632451a684df100f`, `cec5ab0481193dc9e6f3ab692b5f5a3456d92055` |
| Benchmark run folders named after the three benchmark shops (42 paths) | `checks/results/2026-11-07-benchmark/…/runs/(httpx\|pw)-www.<shop>/`, same under `2026-12-08-benchmark` | `55243c9aa4a442658235d854afb6a4129ad07db7`, `f33ce2799af46787b1e3933f9457f1999e26e94b` |
| Shop and site hosts inside other files | `checks/request.yml` (5 versions), `docs/benchmarks.md` (3), `docs/build-progress.md` (8), the benchmarks' `results.json`, `log.txt`, `meta.json` | several |
| One battle site described so it can be found, and real page titles and sizes in guard fixtures | `docs/battle.md`, 16 fixtures under `tests/guard/fixtures/` | `72493bfb91c72d894ebe98436488788e207aab65`, `8a566baf0441b97b30f98b87632451a684df100f` and later |

`64e918f896acf979ebfc7981c5b02758c510ef43` removed the site list and results from the tree on
9 Dec, but every commit before it still holds them: 14 commits on `main` hold the battle files,
41 hold the shop-named folders, and the tags `v0.1.0` and `v0.1.0-rc1` hold the shop-named
folders (not the battle files).

GitHub also still serves commits that are on no branch (from deleted run branches). Their
ancestors hold the same files. The ones found through the Events API and the proof files:

```
1c61a983176259f8f5b9e20af000b2745ff7cd12
21c4b42988676deea2fe79e3f2626245082ece5c
3e23ad6da4af479c884e0f3003333c8e25cbcacb
47d6d8ca56afdba807aa31e55207b7b30f0b9742
9015d51a7fb4bc90f599e23b98777a1ae7144f38
a902a349d5ccef7248f4debac4c09014b45ff391
de8709c24079352fef0011b137a26dd3837b088d
e0d2e195fcfa628327667b809cc443ec93657223
e50294936e0d6d6870eea56c9481951202c57316
```

The Events API lists only the heads of pushes from the last 90 days, so this list may not be
complete.

Checked and clean: commit and tag messages; the issue tracker except issue 2 (rows by kind of
site, no host, but it is about the battle's disagreements); the logs of four sampled workflow
runs; the 0.1.0 wheel and sdist on PyPI (no battle data: the sdist has one fixture title copied
from a benchmark shop page, which names no shop, and a URL-cleaning test written before the
battle whose made-up host later turned up in the site list). PyPI files cannot be replaced,
and nothing in them needs to be.

## Judgement

Rewriting the history removes the data from every branch and tag. It does not remove it from
GitHub: the old commits stay reachable by id until GitHub Support runs garbage collection, and
the full list of unreachable commits cannot be read from outside. GitHub's process for this
is: rewrite, force-push, then ask Support to remove cached views and dereference the old
commits. With no forks and no pull requests ever, Support can do it, but when is up to them.

Deleting the repository and creating it again under the same name removes every old object at
once, with nothing left to ask for. What is lost: 1 star, issue 2 (it should go anyway), the
workflow run history and the GitHub release pages (re-created below from the same files).
PyPI keeps working: the project and its files live on PyPI, not on GitHub.

**Recommendation: path B, re-create the repository.** It is complete the moment it is done,
the loss is small at this size, and it does not depend on Support. Use path A only if keeping
the repository's id matters more than that (then send the Support request the same day).

Anyone who cloned or forked before the cleanup keeps a copy. That cannot be recalled.

## Steps on the laptop

Commands for macOS or Linux with `git`, `gh` (logged in as the owner), `uv` and a checkout of
the private vault. Set the two paths first.

```bash
export VAULT=~/steadydata-battles/scrapewatch
```

```bash
export WORK=~/sw-cleanup
```

### 1. Merge the review branch and drop the other branches (both paths)

Review `last-pass-1213` first (compare `main...last-pass-1213` on GitHub). Then:

```bash
git clone https://github.com/siddharthkumarx/scrapewatch.git "$WORK/premerge"
```

```bash
cd "$WORK/premerge" && git merge --ff-only origin/last-pass-1213 && git push origin main
```

```bash
for b in last-pass-1213 guard-fix-2 alerts-close-1211 popo/tender-euler-trl0y0; do gh api -X DELETE "repos/siddharthkumarx/scrapewatch/git/refs/heads/$b"; done
```

```bash
git ls-remote --heads --tags https://github.com/siddharthkumarx/scrapewatch.git
```

The last command must list only `main`, `v0.1.0` and `v0.1.0-rc1` (and their `^{}` lines).

Turn Actions off until the end, so that the pushes below start no workflow (a pushed tag
starts `release.yml`):

```bash
gh api -X PUT repos/siddharthkumarx/scrapewatch/actions/permissions -F enabled=false
```

### 2. Inputs that stay outside the repository

```bash
pip install --user git-filter-repo && git filter-repo --version
```

(or `brew install git-filter-repo`; `--sensitive-data-removal` below needs git-filter-repo 2.47
or newer, and git 2.36 or newer.)

```bash
mkdir -p "$WORK/private/keep" && cd "$WORK/premerge" && uv sync --group dev
```

```bash
BATTLE_VAULT_DIR="$VAULT" uv run python -m battle.leaks --replacements "$WORK/private/replace.txt"
```

`replace.txt` maps the three benchmark shops to `shopify-store-a.invalid`,
`shopify-store-b.invalid` and `shopify-store-c.invalid` (the names the public docs already use)
and every other vault host to `site.invalid`. It names the sites, so it never goes into the
repository (the command refuses a path inside it).

The files whose old versions describe sites are removed from the whole history and their
current, clean versions are put back in one commit:

```bash
cat > "$WORK/private/keep-list.txt" <<'EOF'
docs/battle.md
tests/guard/fixtures/generic.challenge.client_challenge.yml
tests/guard/fixtures/generic.consent.wall.not_found_ok.yml
tests/guard/fixtures/generic.empty.app_shell.long_page_ok.yml
tests/guard/fixtures/generic.empty.app_shell.soft_404.yml
tests/guard/fixtures/generic.empty.app_shell.yml
tests/guard/fixtures/generic.empty.no_results.platform.yml
tests/guard/fixtures/generic.empty.no_results.rich_text_ok.yml
tests/guard/fixtures/generic.empty.no_results.script_string_ok.yml
tests/guard/fixtures/generic.error_page.soft_404.name_ok.yml
tests/guard/fixtures/generic.error_page.title.server_error.yml
tests/guard/fixtures/generic.rate_limit.text.not_found_ok.yml
tests/guard/fixtures/generic.redirect.meta_refresh.content_first.yml
tests/guard/fixtures/generic.redirect.meta_refresh.reload_ok.yml
tests/guard/fixtures/generic.redirect.meta_refresh.yml
tests/guard/fixtures/hcaptcha.captcha.not_found_ok.yml
tests/guard/fixtures/imperva.challenge.not_found_ok.yml
EOF
```

```bash
cd "$WORK/premerge" && tar -cf - $(cat "$WORK/private/keep-list.txt") | tar -xf - -C "$WORK/private/keep"
```

None of these files is in the `v0.1.0` tag, so the tag's tree keeps every file it had.

### 3. Rewrite a fresh clone

```bash
git clone https://github.com/siddharthkumarx/scrapewatch.git "$WORK/rewrite" && cd "$WORK/rewrite"
```

```bash
git filter-repo --sensitive-data-removal --invert-paths \
  --path battle/sites.yaml --path battle/labels.yaml --path battle/candidates.yaml \
  --path checks/results/battle-2026-12-08/ --path checks/results/battle-2026-12-08-r2/ \
  --path-regex '^checks/results/[^/]+-benchmark/benchmarks/output/runs/(httpx|pw)-www\.' \
  --paths-from-file "$WORK/private/keep-list.txt" \
  --replace-text "$WORK/private/replace.txt"
```

It takes about three minutes. Keep its output: the "First Changed Commit(s)" lines go into the
Support request of path A. `.git/filter-repo/commit-map` maps every old commit id to its new
one. Then put the clean files back:

```bash
cp -R "$WORK/private/keep/." . && git add $(cat "$WORK/private/keep-list.txt")
```

```bash
git commit -s -m "Restore docs/battle.md and guard fixtures without per-site values"
```

### 4. Check before anything is pushed

```bash
BATTLE_VAULT_DIR="$VAULT" uv run python -m battle.leaks --history
```

It must print 0 findings. Then the tree must be the reviewed one, byte for byte (same tree
id), and the tests must pass:

```bash
test "$(git rev-parse 'HEAD^{tree}')" = "$(git -C "$WORK/premerge" rev-parse 'HEAD^{tree}')" && echo "same tree"
```

```bash
uv sync --group dev --extra httpx && uv run pytest -m "not live" -q
```

Keep a backup of the old history before the repository is deleted or force-pushed, in the
private folder only (it holds the data and must never be pushed anywhere public):

```bash
git -C "$WORK/premerge" bundle create "$WORK/private/old.bundle" --all
```

Two proof files point at old commits (`proof/runs/battle-2026-12-08.json` and
`battle-2026-12-08-r2.json`, field `commit`). Map them to the new ids:

```bash
for f in proof/runs/*.json proof/rescored/*.json; do old=$(grep -o '"commit": "[0-9a-f]\{40\}"' "$f" | grep -o '[0-9a-f]\{40\}'); new=$(awk -v o="$old" '$1==o {print $2}' .git/filter-repo/commit-map); if [ -n "$old" ] && [ -n "$new" ]; then sed -i.bak "s/$old/$new/" "$f" && rm "$f.bak"; fi; done
```

```bash
git commit -s -am "proof: commit ids of the rewritten history"
```

The other two (`21c4b42…`, `9015d51…`) were on deleted run branches and have no new id; they
stay as the run's own record.

### 5a. Path B (recommended): re-create the repository

Save the release files first; the release pages go with the repository.

```bash
mkdir -p "$WORK/private/release" && gh release download v0.1.0 -R siddharthkumarx/scrapewatch -D "$WORK/private/release"
```

```bash
gh auth refresh -h github.com -s delete_repo && gh repo delete siddharthkumarx/scrapewatch --yes
```

```bash
gh repo create siddharthkumarx/scrapewatch --public --disable-wiki
```

```bash
gh api -X PUT repos/siddharthkumarx/scrapewatch/actions/permissions -F enabled=false
```

```bash
git remote remove origin 2>/dev/null; git remote add origin https://github.com/siddharthkumarx/scrapewatch.git
```

```bash
git push -u origin main && git push origin v0.1.0 v0.1.0-rc1
```

Then, in this order:

1. Secrets `BATTLE_VAULT_KEY` and `BATTLE_VAULT_REPO` (Settings → Secrets → Actions), the
   repository variable `PYPI_PUBLISH=true`, and the environment `pypi` with the owner as
   required reviewer (docs/publish-checklist.md, section 3).
2. Description, topics, website, social preview and features from docs/repo-settings.md;
   private vulnerability reporting, secret scanning and Dependabot alerts on.
3. PyPI → scrapewatch → Publishing: the trusted publisher names owner `siddharthkumarx`, repo
   `scrapewatch`, workflow `release.yml`, environment `pypi`. Check it is still listed; if
   PyPI shows it as invalid for the new repository, remove it and add it again with the same
   values.
4. The `v0.1.0` release: `gh release create v0.1.0 "$WORK"/private/release/* --title v0.1.0
   --notes "$(python3 scripts/release_notes.py 0.1.0)"`.
5. Actions on again: `gh api -X PUT repos/siddharthkumarx/scrapewatch/actions/permissions -F
   enabled=true`. The weekly battle keeps its schedule from `battle.yml`.

### 5b. Path A: force-push and ask Support

```bash
git remote remove origin 2>/dev/null; git remote add origin https://github.com/siddharthkumarx/scrapewatch.git
```

```bash
git push --force origin main && git push --force origin v0.1.0 v0.1.0-rc1
```

Delete issue 2 (Issues → the issue → Delete issue), turn Actions back on as in 5a, step 5,
and send the request below the same day at https://support.github.com/contact (topic:
removing sensitive data). Paste the "First Changed Commit(s)" lines from step 3 where marked.

> Repository: https://github.com/siddharthkumarx/scrapewatch (public, owner siddharthkumarx).
>
> Files holding third-party site data (a site list, per-site labels and per-site results) were
> committed between 2026-11-07 and 2026-12-09. I removed them from every branch and tag with
> git filter-repo --sensitive-data-removal and force-pushed `main`, `v0.1.0` and `v0.1.0-rc1`
> on <date>. Please remove cached views of the old commits and run garbage collection so that
> they are no longer served by id.
>
> Pull requests affected: none (the repository has never had a pull request). Forks: none.
>
> First changed commits reported by git filter-repo: <paste>
>
> Commits that added or changed the files: 4df377ac96ec545ea5143c10e3d14e3491094671,
> deb898f443ab8d5182ec991af5b776dfdbbc6643, 08d6c08073fd4ceec5d9cf403a4eb08446343071,
> 8a566baf0441b97b30f98b87632451a684df100f, 8c04e03adf673dd65e8f6ffd9bd2919b966006cf,
> cec5ab0481193dc9e6f3ab692b5f5a3456d92055, 5e5c921f05d4780249497dad91797a82160296e2,
> 72493bfb91c72d894ebe98436488788e207aab65, 55243c9aa4a442658235d854afb6a4129ad07db7,
> f33ce2799af46787b1e3933f9457f1999e26e94b.
>
> Commits on no branch that you still serve and whose history holds the files:
> 1c61a983176259f8f5b9e20af000b2745ff7cd12, 21c4b42988676deea2fe79e3f2626245082ece5c,
> 3e23ad6da4af479c884e0f3003333c8e25cbcacb, 47d6d8ca56afdba807aa31e55207b7b30f0b9742,
> 9015d51a7fb4bc90f599e23b98777a1ae7144f38, a902a349d5ccef7248f4debac4c09014b45ff391,
> de8709c24079352fef0011b137a26dd3837b088d, e0d2e195fcfa628327667b809cc443ec93657223,
> e50294936e0d6d6870eea56c9481951202c57316. There may be more from deleted branches.
>
> Paths: battle/sites.yaml, battle/labels.yaml, battle/candidates.yaml,
> checks/results/battle-2026-12-08/, checks/results/battle-2026-12-08-r2/, and the folders
> under checks/results/*-benchmark/benchmarks/output/runs/ whose names start with
> httpx-www. or pw-www.

### 6. After either path

- Old commit links fail: `https://github.com/siddharthkumarx/scrapewatch/commit/4df377ac96ec545ea5143c10e3d14e3491094671`
  must give 404 (path B at once; path A once Support has answered).
- Insights → Traffic (owner only) shows clones and visitors of the last 14 days; note them in
  the vault, not here.
- Delete `$WORK/premerge` and `$WORK/rewrite` when done. Keep `$WORK/private` (bundle, replace
  list) out of every public place, or delete it once the vault holds what it needs.
- Then release 0.2.0 on the new history: docs/publish-checklist.md section 5. Tag only after
  the history is clean, so that `v0.2.0` never points at a commit that holds the files.

## Rehearsal

The same filter-repo command ran on a copy of this branch (as `main`, with both tags) in the
build session on 2026-12-13: 108 commits rewritten in 173 s, `--history` 0 findings, the old
titles and the described site in no commit, the final tree identical to the branch, `v0.1.0`
rewritten as an annotated tag without the shop-named folders, and the commit map written.
