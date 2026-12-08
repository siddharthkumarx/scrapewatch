"""Open or update the one GitHub issue labelled ``battle`` when a run has new disagreements.

    python -m battle.issue --run checks/results/battle-2026-12-13 [--dry-run]

A disagreement is a page where scrapewatch's label is outside what its truth accepts (a false
alarm or a miss, docs/battle.md). It is new when the previous published run did not have the
same (host, page, truth, label). Needs ``GITHUB_TOKEN`` and ``GITHUB_REPOSITORY`` unless
``--dry-run``; the issue lists sites by category and links their committed feature files.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

LABEL = "battle"
TITLE = "Battle test: new disagreements"
API = "https://api.github.com"


def key(d: dict[str, Any]) -> tuple[str, str, str, str]:
    return (d["host"], d["role"], d["truth"], d["guard"])


def previous_run(run_dir: Path) -> Path | None:
    runs = sorted(
        p for p in run_dir.parent.glob("battle-*") if p.is_dir() and p.name < run_dir.name
    )
    runs = [p for p in runs if (p / "metrics.json").exists()]
    return runs[-1] if runs else None


def new_disagreements(
    current: list[dict[str, Any]], previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen = {key(d) for d in previous}
    return [d for d in current if key(d) not in seen]


def body(run: dict[str, Any], new: list[dict[str, Any]], run_dir: str, repo: str) -> str:
    fa, catch = run["false_alarm"], run["catch"]
    lines = [
        f"Run `{run['run']['id']}` ({run['run']['date']}, rules {run['run']['rules_version']}): "
        f"false-alarm rate {fa['rate']} ({fa['count']} of {fa['base']}), "
        f"catch rate {catch['rate']} ({catch['count']} of {catch['base']}).",
        "",
        f"{len(new)} disagreement(s) not in the previous run:",
        "",
        "| Kind | Category | Page | Truth | scrapewatch | Rule | Edge | Features |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in new[:60]:
        link = f"https://github.com/{repo}/blob/main/{run_dir}/sites/{d['host']}.json"
        lines.append(
            f"| {d['kind']} | {d['category']} | {d['role']} | {d['truth']} | {d['guard']} | "
            f"{d.get('rule_id') or '-'} | {d['edge']} | [file]({link}) |"
        )
    if len(new) > 60:
        lines.append(f"\n{len(new) - 60} more in `{run_dir}/metrics.json`.")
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
    ap.add_argument("--run", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    run_dir = Path(args.run)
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
    text = body(run, new, run_dir.as_posix(), repo)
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
