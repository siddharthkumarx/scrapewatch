"""Splits of a stored battle run: status class, status-only baseline, rate limits, exact label."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from battle import splits as sp
from battle import vault


def page(
    truth: str | None, status: int | None, label: str, key: str | None = None
) -> dict[str, Any]:
    return {
        "role": "listing",
        "path": "/",
        "httpx": {"status": status, "label": label} if status is not None else {"label": label},
        "truth": truth,
        "review_key": key,
    }


SITES: list[dict[str, Any]] = [
    {
        "host": "a.test",
        "pages": [
            page("ok", 200, "ok"),
            page("ok", 200, "empty"),  # a false alarm on a page with content
            page("not_found", 404, "error_page"),
            page("empty", 200, "ok"),  # a 2xx miss
            page("empty", 200, "empty"),  # a 2xx catch the status alone misses
            page("rate_limit", 429, "rate_limit"),
            page("captcha", 403, "challenge"),  # caught, not the exact label
            page("block", 403, "block"),
            page(None, 200, "ok", key="k1"),  # truth from a review label
            page(None, 200, "ok", key="nope"),  # still in review: not scored
            page("unreachable", None, "error"),
        ],
    },
    {"host": "b.test", "pages": [{"role": "home", "path": "/", "httpx": None, "truth": "ok"}]},
]
LABELS = {"k1": {"truth": "error_page"}}


@pytest.mark.parametrize(
    ("status", "label"),
    [
        (None, "error"),
        (200, "ok"),
        (204, "ok"),
        (404, "error_page"),
        (410, "error_page"),
        (401, "login"),
        (429, "rate_limit"),
        (503, "error_page"),
        (403, "block"),
        (451, "block"),
        (302, "block"),
    ],
)
def test_status_only_baseline(status: int | None, label: str) -> None:
    assert sp.status_only(status) == label


def test_splits_of_a_small_run() -> None:
    s = sp.splits(SITES, LABELS)
    assert s["guard"]["false_alarm"]["count"] == 1
    assert s["guard"]["false_alarm"]["base"] == 3
    assert s["false_alarm_by_truth"]["ok"]["count"] == 1
    assert s["false_alarm_by_truth"]["ok"]["base"] == 2
    assert s["false_alarm_by_truth"]["not_found"]["base"] == 1
    # problems: empty x2, rate_limit, captcha, block, error_page (review label)
    assert s["guard"]["catch"] == {"count": 4, "base": 6, "rate": 0.6667, "ci95": [0.3, 0.9032]}
    assert s["by_status"]["2xx"]["count"] == 1
    assert s["by_status"]["2xx"]["base"] == 3
    assert s["by_status"]["2xx_by_truth"] == {"empty": 2, "error_page": 1}
    assert s["by_status"]["other"]["count"] == 3
    base = s["status_only_baseline"]
    assert base["catch"]["count"] == 3  # 429, 403, 403
    assert base["false_alarm"]["count"] == 0
    assert base["caught_by_guard_only"] == 1
    assert base["caught_by_baseline_only"] == 0
    assert s["rate_limit"]["share_of_problems"]["count"] == 1
    assert s["rate_limit"]["catch_without"] == {
        "count": 3,
        "base": 5,
        "rate": 0.6,
        "ci95": [0.2307, 0.8824],
    }
    assert s["exact_label"]["captcha"]["count"] == 0
    assert s["exact_label"]["block"]["count"] == 1
    assert "challenge" not in s["exact_label"]


def test_main_writes_counts_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = tmp_path / "battle-2026-12-20"
    (run / "sites").mkdir(parents=True)
    (run / "sites" / "a.test.json").write_text(json.dumps(SITES[0]), "utf-8")
    (run / "metrics.json").write_text(json.dumps({"run": {"rules_version": "2026.12.3"}}))
    labels = tmp_path / "labels.yaml"
    labels.write_text("labels:\n  - {key: k1, truth: error_page}\n", "utf-8")
    monkeypatch.setattr(vault, "require", lambda: None)
    out = tmp_path / "public"
    args = ["--in", str(run), "--id", run.name, "--labels", str(labels), "--out", str(out)]
    assert sp.main(args) == 0
    written = (out / f"{run.name}.json").read_text("utf-8")
    assert "a.test" not in written
    data = json.loads(written)
    assert data["run"]["rules_version"] == "2026.12.3"
    assert data["guard"]["catch"]["count"] == 4
    assert "guard caught 4 of 6, baseline 3 of 6" in capsys.readouterr().out
