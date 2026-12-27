# Proof: every battle run

This folder is written by `scripts/visuals/proof.py` from the committed battle runs
(`proof/runs/battle-*.json`) and is never edited by hand. Method, truth
table and rules: [docs/battle.md](../docs/battle.md). Every interval is a 95% Wilson
score interval from the run's own counts; the false-alarm column gives the rate and
its 95% upper bound. The same rows, with every count, are in
[history.csv](history.csv).

<p align="center">
  <img src="trend.svg" width="760" alt="Battle runs from 8 Dec 2026 to 27 Dec 2026: false alarms 0.6% in the newest run (95% upper bound 1%), problems caught 82% (95% interval 77.7–85.7%), 7 runs.">
</p>

| Run | Rules | Sites reached | Pages scored | False alarms (95% interval) | Problems caught (95% interval) | Caught per label (95% interval) | Actions minutes |
|---|---|---|---|---|---|---|---|
| [2026-12-08](../proof/runs/battle-2026-12-08.json) (battle-2026-12-08) | 2026.11.0 | 293 of 293 | 765 | 0.5% (3 of 617; 0.17–1.4%) | 65.5% (97 of 148; 57.6–72.7%) | blocks 8 of 8 (67.6–100%); challenges 2 of 2 (34.2–100%); rate limits 84 of 84 (95.6–100%); empty pages 0 of 46 (0–7.7%); error pages 3 of 4 (30.1–95.4%); redirects 0 of 4 (0–49%) | not recorded |
| [2026-12-08](../proof/runs/battle-2026-12-08-r2.json) (battle-2026-12-08-r2) | 2026.12.0 | 292 of 293 | 790 | 0% (0 of 645; 0–0.59%) | 60.7% (88 of 145; 52.6–68.3%) | blocks 8 of 8 (67.6–100%); challenges 2 of 2 (34.2–100%); rate limits 66 of 66 (94.5–100%); empty pages 5 of 61 (3.5–17.8%); error pages 3 of 4 (30.1–95.4%); redirects 4 of 4 (51–100%) | not recorded |
| [2026-12-09](../proof/runs/battle-2026-12-09.json) (battle-2026-12-09) | 2026.12.0 | 990 of 1,000 | 2,668 | 0.4% (10 of 2,301; 0.24–0.8%) | 71.4% (262 of 367; 66.6–75.8%) | blocks 24 of 25 (80.5–99.3%); challenges 28 of 34 (66.5–91.6%); captchas 68 of 71 (88.3–98.6%); rate limits 126 of 126 (97–100%); empty pages 8 of 93 (4.4–16.1%); error pages 6 of 13 (23.2–70.9%); login walls 2 of 2 (34.2–100%); redirects 0 of 3 (0–56.1%) | 171.6 |
| [2026-12-09](../proof/runs/battle-2026-12-09-r2.json) (battle-2026-12-09-r2) | 2026.12.1 | 989 of 1,000 | 2,695 | 0.04% (1 of 2,335; 0.01–0.24%) | 71.7% (258 of 360; 66.8–76.1%) | blocks 25 of 26 (81.1–99.3%); challenges 27 of 28 (82.3–99.4%); captchas 68 of 71 (88.3–98.6%); rate limits 122 of 122 (97–100%); empty pages 8 of 96 (4.3–15.6%); error pages 6 of 12 (25.4–74.6%); login walls 2 of 2 (34.2–100%); redirects 0 of 3 (0–56.1%) | 181.9 |
| [2026-12-13](../proof/runs/battle-2026-12-13.json) (battle-2026-12-13) | 2026.12.1 | 989 of 1,000 | 2,649 | 0.04% (1 of 2,296; 0.01–0.25%) | 74.5% (263 of 353; 69.7–78.8%) | blocks 24 of 24 (86.2–100%); challenges 26 of 29 (73.6–96.4%); captchas 68 of 72 (86.6–97.8%); rate limits 127 of 127 (97.1–100%); empty pages 8 of 83 (5–17.9%); error pages 8 of 13 (35.5–82.3%); login walls 2 of 2 (34.2–100%); redirects 0 of 3 (0–56.1%) | 170.2 |
| [2026-12-20](../proof/runs/battle-2026-12-20.json) (battle-2026-12-20) | 2026.12.4 | 987 of 1,000 | 2,673 | 0.04% (1 of 2,329; 0.01–0.24%) | 71.2% (245 of 344; 66.2–75.8%) | blocks 27 of 27 (87.5–100%); challenges 26 of 27 (81.7–99.3%); captchas 69 of 70 (92.3–99.8%); rate limits 102 of 102 (96.4–100%); empty pages 10 of 101 (5.5–17.3%); error pages 9 of 13 (42.4–87.3%); login walls 2 of 2 (34.2–100%); redirects 0 of 2 (0–65.8%) | 169.3 |
| [2026-12-27](../proof/runs/battle-2026-12-27.json) (battle-2026-12-27) | 2026.12.5 | 983 of 1,000 | 2,595 | 0.6% (14 of 2,244; 0.37–1%) | 82% (288 of 351; 77.7–85.7%) | blocks 28 of 28 (87.9–100%); challenges 26 of 27 (81.7–99.3%); captchas 70 of 70 (94.8–100%); rate limits 132 of 132 (97.2–100%); empty pages 18 of 76 (15.5–34.4%); error pages 10 of 14 (45.4–88.3%); login walls 2 of 2 (34.2–100%); redirects 2 of 2 (34.2–100%) | 156.1 |

## Re-scored stored runs

A re-scored stored run is a committed run scored again from the features it stored,
with newer rules and truth table (`python -m battle.metrics --rescore`). No page is
read again, so it is not a new battle run; the run's own file above stays as it was
published. The configured mode gives the guard the listing's item count, as a user
who knows the listing sets it ([docs/battle.md](../docs/battle.md#scoring)).

| Run | Rules: published, re-scored | Pages scored | False alarms (95% interval) | Problems caught (95% interval) | Configured mode: caught (95% interval) | Labels, truths changed |
|---|---|---|---|---|---|---|
| [2026-12-09](../proof/rescored/battle-2026-12-09.json) (battle-2026-12-09) | 2026.12.0, 2026.12.2 | 2,675 | 0.1% (3 of 2,312; 0.04–0.38%) | 75.2% (273 of 363; 70.5–79.4%) | 96.4% (350 of 363; 94–97.9%) | 22, 13 |
| [2026-12-09](../proof/rescored/battle-2026-12-09-r2.json) (battle-2026-12-09-r2) | 2026.12.1, 2026.12.2 | 2,704 | 0.04% (1 of 2,347; 0.01–0.24%) | 73.9% (264 of 357; 69.2–78.2%) | 96.4% (344 of 357; 93.9–97.9%) | 6, 14 |

## Cases in the newest run (2026-12-27, battle-2026-12-27)

Each case is a page whose truth the two reads (httpx and a browser) decided, or a person labelled
from the review queue. The battle wants at least 200 cases of each hard label and 2,000 pages that were
fine in every run; a label below that is marked, not hidden.

| Truth | Cases | Wanted | |
|---|---|---|---|
| blocks | 28 | 200 | under 200: 172 short |
| challenges | 27 | 200 | under 200: 173 short |
| captchas | 70 | 200 | under 200: 130 short |
| empty pages | 76 | 200 | under 200: 124 short |
| fine pages | 2,244 | 2,000 | enough |
