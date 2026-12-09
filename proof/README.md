# Proof: every battle run

This folder is written by `scripts/visuals/proof.py` from the committed battle runs
(`checks/results/battle-*/metrics.json`) and is never edited by hand. Method, truth
table and rules: [docs/battle.md](../docs/battle.md). Every interval is a 95% Wilson
score interval from the run's own counts; the false-alarm column gives the rate and
its 95% upper bound. The same rows, with every count, are in
[history.csv](history.csv).

<p align="center">
  <img src="trend.svg" width="760" alt="Battle runs from 8 Dec 2026 to 8 Dec 2026: false alarms 0% in the newest run (95% upper bound 0.6%), problems caught 60.7% (95% interval 52.6–68.3%), 2 runs.">
</p>

| Run | Rules | Sites reached | Pages scored | False alarms (95% upper bound) | Problems caught (95% interval) | Caught per label (95% interval) | Actions minutes |
|---|---|---|---|---|---|---|---|
| [2026-12-08](../checks/results/battle-2026-12-08/) (battle-2026-12-08) | 2026.11.0 | 293 of 293 | 765 | 0.5% (3 of 617; at most 1.4%) | 65.5% (97 of 148; 57.6–72.7%) | blocks 8 of 8 (67.6–100%); challenges 2 of 2 (34.2–100%); rate limits 84 of 84 (95.6–100%); empty pages 0 of 46 (0–7.7%); error pages 3 of 4 (30.1–95.4%); redirects 0 of 4 (0–49%) | not recorded |
| [2026-12-08](../checks/results/battle-2026-12-08-r2/) (battle-2026-12-08-r2) | 2026.12.0 | 292 of 293 | 790 | 0% (0 of 645; at most 0.6%) | 60.7% (88 of 145; 52.6–68.3%) | blocks 8 of 8 (67.6–100%); challenges 2 of 2 (34.2–100%); rate limits 66 of 66 (94.5–100%); empty pages 5 of 61 (3.5–17.8%); error pages 3 of 4 (30.1–95.4%); redirects 4 of 4 (51–100%) | not recorded |

## Cases in the newest run (2026-12-08, battle-2026-12-08-r2)

Each case is a page whose truth two independent reads decided, or a person labelled
from the review queue. The battle wants at least 200 cases of each hard label and 2,000 pages that were
fine in every run; a label below that is marked, not hidden.

| Truth | Cases | Wanted | |
|---|---|---|---|
| blocks | 8 | 200 | under 200: 192 short |
| challenges | 2 | 200 | under 200: 198 short |
| captchas | 0 | 200 | under 200: 200 short |
| empty pages | 61 | 200 | under 200: 139 short |
| fine pages | 645 | 2,000 | under 2,000: 1,355 short |
