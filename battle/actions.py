"""The GitHub Actions minutes one battle run used, from the run's own jobs (public API).

    python -m battle.actions --repo OWNER/NAME --run-id ID --out actions.json

Called by the publish job of .github/workflows/battle.yml before metrics are computed; the
result goes into ``metrics.json`` under ``run.actions``. Minutes are job wall time from the
API's ``started_at`` and ``completed_at``; the job still running (publish) counts up to now.
``billable_minutes`` rounds every job up to a whole minute, as GitHub bills private
repositories (public repositories run free); ``longest_read_minutes`` is the slowest shard,
which must stay under the 30-minute job limit.

It also counts the shards that pushed to the vault (``shards_pushed``), the shards whose push
failed (``push_failed``) and the shards that ended without pushing, such as a runner that
GitHub shut down (``shards_lost``). With ``--require-pushes`` the command fails when a push
failed or the jobs cannot be read: then the run publishes nothing (fail closed). A lost
shard only leaves its sites unread; the publish gate decides whether enough were reached.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

API = "https://api.github.com"
JOB_LIMIT_MINUTES = 30
PUSH_STEP = "Push the shard to the vault"


def _t(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def summarise(jobs: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    rows = []
    for j in jobs:
        start = _t(j.get("started_at"))
        if start is None:
            continue
        end = _t(j.get("completed_at")) or now
        minutes = max(0.0, (end - start).total_seconds() / 60)
        rows.append({"name": j.get("name", ""), "minutes": round(minutes, 2)})
    reads = [r["minutes"] for r in rows if r["name"].startswith("read")]
    pushes = [
        next(
            (s.get("conclusion") for s in j.get("steps") or [] if s.get("name") == PUSH_STEP), None
        )
        for j in jobs
        if str(j.get("name", "")).startswith("read")
    ]
    return {
        "jobs": len(rows),
        "minutes": round(sum(r["minutes"] for r in rows), 1),
        "billable_minutes": sum(math.ceil(r["minutes"]) for r in rows),
        "read_jobs": len(reads),
        "longest_read_minutes": round(max(reads), 1) if reads else None,
        "job_limit_minutes": JOB_LIMIT_MINUTES,
        "within_limit": all(m < JOB_LIMIT_MINUTES for m in reads),
        "shards_pushed": pushes.count("success"),
        "push_failed": pushes.count("failure"),
        "shards_lost": sum(1 for p in pushes if p not in ("success", "failure")),
        "source": "GitHub Actions jobs API (started_at, completed_at)",
    }


def fetch(repo: str, run_id: str, token: str | None) -> list[dict[str, Any]]:
    headers = {"accept": "application/vnd.github+json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    jobs: list[dict[str, Any]] = []
    with httpx.Client(headers=headers, timeout=30) as c:
        for page in range(1, 6):
            r = c.get(
                f"{API}/repos/{repo}/actions/runs/{run_id}/jobs",
                params={"per_page": 100, "page": page},
            )
            r.raise_for_status()
            batch = r.json().get("jobs", [])
            jobs += batch
            if len(batch) < 100:
                break
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--require-pushes",
        action="store_true",
        help="exit 1 when a shard's vault push failed or the jobs cannot be read",
    )
    args = ap.parse_args()
    try:
        jobs = fetch(args.repo, args.run_id, os.environ.get("GITHUB_TOKEN"))
        out = summarise(jobs, datetime.now(tz=timezone.utc))
    except httpx.HTTPError as exc:  # the run is still published; the minutes say why not
        out = {"error": f"jobs API: {type(exc).__name__}"}
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n", "utf-8")
    print(json.dumps(out))
    if args.require_pushes and ("error" in out or out["push_failed"] or not out["shards_pushed"]):
        print("a shard's vault push failed (or cannot be checked): nothing is published")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
