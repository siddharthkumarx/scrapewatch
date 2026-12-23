"""Open or update the one GitHub issue labelled ``battle`` when a run has new disagreements.

    python -m battle.issue --run battle-2026-12-13 [--dry-run]

A disagreement is a page where scrapewatch's label is outside what its truth accepts (a false
alarm or a miss, docs/battle.md). It is new when the previous published run did not have the
same (host, page, truth, label). The runs are read from the private vault (battle/vault.py);
the issue is public, so it holds counts only: new disagreements grouped by kind, tier,
category, page, truth, label, rule and bot-defence vendor, never a host, URL or excerpt.
Needs ``GITHUB_TOKEN`` and ``GITHUB_REPOSITORY`` unless ``--dry-run``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

from battle import vault

LABEL = "battle"
TITLE = "Battle test: new disagreements"
API = "https://api.github.com"


def key(d: dict[str, Any]) -> tuple[str, str, str, str]:
    return (d["host"], d["role"], d["truth"], d["guard"])


def previous_run(run_dir: Path) -> Path | None:
    runs = sorted(
        p
        for p in run_dir.parent.glob("battle-*")
        if p.is_dir() and p.name < run_dir.name and (p / "metrics.json").exists()
    )
    return runs[-1] if runs else None


def new_disagreements(
    current: list[dict[str, Any]], previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen = {key(d) for d in previous}
    return [d for d in current if key(d) not in seen]


MIN_CELL = 5  # a smaller group could point at one site (W-26 of the 11 December audit)


def body(run: dict[str, Any], new: list[dict[str, Any]]) -> str:
    """The public text: counts by kind, truth, label and rule, and no cell under ``MIN_CELL``.

    Tier, category, page role and vendor are left out on purpose: with them a row of one or
    two pages names a site to anyone who knows the list. Smaller groups are added up in one
    line; the per-site files stay in the private vault.
    """
    fa, catch = run["false_alarm"], run["catch"]
    groups = Counter((d["kind"], d["truth"], d["guard"], d.get("rule_id") or "-") for d in new)
    shown = {g: n for g, n in groups.items() if n >= MIN_CELL}
    small = sum(n for n in groups.values() if n < MIN_CELL)
    lines = [
        f"Run `{run['run']['id']}` ({run['run']['date']}, rules {run['run']['rules_version']}): "
        f"false-alarm rate {fa['rate']} ({fa['count']} of {fa['base']}), "
        f"catch rate {catch['rate']} ({catch['count']} of {catch['base']}).",
        "",
        f"{len(new)} disagreement(s) not in the previous run, by kind (counts only; the "
        "per-site files are in the private battle vault):",
        "",
        "| Kind | Truth | scrapewatch | Rule | Pages |",
        "|---|---|---|---|---|",
    ]
    for g, n in sorted(shown.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append("| " + " | ".join(g) + f" | {n} |")
    if small:
        lines.append(f"| in groups of fewer than {MIN_CELL} pages | | | | {small} |")
    lines += [
        "",
        "Fix with a guard rule that names a vendor signal or a generic pattern (never one host), "
        "a fixture built from the recorded features, and a rules_version bump (docs/battle.md).",
    ]
    return "\n".join(lines)


def call(method: str, path: str, token: str, data: dict[str, Any] | None = None) -> Any:
    req = urllib.request.Request(  # noqa: S310 (API is a fixed https URL)
        API + path,
        method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
        return json.loads(resp.read() or b"null")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="run id, battle-<date>[-rN]")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    vault.require()
    run_dir = vault.results_dir() / args.run
    run = json.loads((run_dir / "metrics.json").read_text("utf-8"))
    prev_dir = previous_run(run_dir)
    prev = (
        json.loads((prev_dir / "metrics.json").read_text("utf-8"))["disagreements"]
        if prev_dir
        else []
    )
    new = new_disagreements(run["disagreements"], prev)
    if not new:
        print("no new disagreements")
        return 0
    repo = os.environ.get("GITHUB_REPOSITORY", "siddharthkumarx/scrapewatch")
    text = body(run, new)
    if args.dry_run:
        print(text)
        return 0
    token = os.environ["GITHUB_TOKEN"]
    issues = call("GET", f"/repos/{repo}/issues?labels={LABEL}&state=open&per_page=10", token)
    if issues:
        num = issues[0]["number"]
        call("POST", f"/repos/{repo}/issues/{num}/comments", token, {"body": text})
        print(f"commented on issue {num}")
    else:
        made = call(
            "POST",
            f"/repos/{repo}/issues",
            token,
            {"title": TITLE, "body": text, "labels": [LABEL]},
        )
        print(f"opened issue {made['number']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
