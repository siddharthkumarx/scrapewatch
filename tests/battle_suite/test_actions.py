"""Actions minutes and the vault-push check of the battle workflow (battle/actions.py)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from battle.actions import PUSH_STEP, summarise

NOW = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)


def job(name: str, start: str, end: str | None, push: str | None) -> dict[str, Any]:
    steps = [] if push is None else [{"name": PUSH_STEP, "conclusion": push}]
    return {
        "name": name,
        "started_at": f"2026-12-09T{start}Z",
        "completed_at": end and f"2026-12-09T{end}Z",
        "steps": steps,
    }


def test_minutes_pushes_and_lost_shards() -> None:
    jobs = [
        job("read (0)", "12:30:00", "12:42:00", "success"),
        job("read (1)", "12:30:00", "12:45:30", "skipped"),  # runner shut down
        job("read (2)", "12:30:00", "12:40:00", "failure"),
        job("publish", "12:46:00", None, None),
    ]
    s = summarise(jobs, NOW)
    assert (s["shards_pushed"], s["push_failed"], s["shards_lost"]) == (1, 1, 1)
    assert s["read_jobs"] == 3
    assert s["longest_read_minutes"] == 15.5
    assert s["within_limit"] is True
    assert s["minutes"] == round(12 + 15.5 + 10 + 14, 1)
