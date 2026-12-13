"""Splits of a stored battle run that the headline numbers do not show (audit W-01, W-04 to W-07).

From a run's per-site files, as the run recorded them (no page read again, no label given
again), this writes the aggregates a reader needs to judge the headline catch rate:

- the catch rate by the status code the scored read got (2xx and any other status);
- a status-only baseline scored with the same families: 2xx ``ok``, 404 and 410
  ``error_page``, 401 ``login``, 429 ``rate_limit``, 5xx ``error_page``, any other status
  ``block``; and the pages only the guard or only the baseline caught;
- the false alarms on pages with content (truth ``ok``) apart from the missing-path probes;
- the rate limits' share of the problem pages, and the catch rate without them;
- for refusals, how often the guard gave the exact label rather than one of its family.

No host, path or title leaves the vault: the output holds counts only.

    python -m battle.splits --in <vault>/results/<run> --id <run> [--out proof/splits]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from battle import vault
from battle.metrics import load_labels, wilson
from battle.truth import FINE, PROBLEMS, accepted

PUBLIC_SPLITS = vault.ROOT / "proof" / "splits"
EXACT = ("captcha", "challenge", "block", "rate_limit")


def status_only(status: int | None) -> str:
    """The label a scraper that reads nothing but the status code would give."""
    if status is None:
        return "error"
    if 200 <= status < 300:
        return "ok"
    if status in (404, 410):
        return "error_page"
    if status == 401:
        return "login"
    if status == 429:
        return "rate_limit"
    if 500 <= status < 600:
        return "error_page"
    return "block"


def _share(n: int, base: int) -> dict[str, Any]:
    return {
        "count": n,
        "base": base,
        "rate": round(n / base, 4) if base else None,
        "ci95": wilson(n, base),
    }


def splits(sites: list[dict[str, Any]], labels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The run's splits, from its pages as recorded (truth from the pair or a review label)."""
    n = Counter[str]()
    by_truth_2xx = Counter[str]()
    exact = Counter[str]()
    exact_base = Counter[str]()
    for s in sites:
        for p in s["pages"]:
            h = p.get("httpx")
            if not h:
                continue
            truth = p.get("truth")
            if truth is None and p.get("review_key") in labels:
                truth = labels[p["review_key"]]["truth"]
            if truth is None or truth == "unreachable":
                continue
            guard = h.get("label") or "error"
            status = h.get("status")
            base = status_only(status)
            g_ok, b_ok = accepted(truth, guard), accepted(truth, base)
            if truth in FINE:
                n["fine"] += 1
                n[f"fine_{truth}"] += 1
                n["guard_fa"] += not g_ok
                n[f"guard_fa_{truth}"] += not g_ok
                n["baseline_fa"] += not b_ok
            elif truth in PROBLEMS:
                cls = "2xx" if status is not None and 200 <= status < 300 else "other"
                n["problems"] += 1
                n[f"problems_{cls}"] += 1
                if cls == "2xx":
                    by_truth_2xx[truth] += 1
                n["guard_caught"] += g_ok
                n[f"guard_caught_{cls}"] += g_ok
                n["baseline_caught"] += b_ok
                n["guard_only"] += g_ok and not b_ok
                n["baseline_only"] += b_ok and not g_ok
                if truth == "rate_limit":
                    n["rate_limit"] += 1
                else:
                    n["guard_caught_no_rl"] += g_ok
                if truth in EXACT:
                    exact_base[truth] += 1
                    exact[truth] += guard == truth
    problems, fine = n["problems"], n["fine"]
    return {
        "guard": {
            "false_alarm": _share(n["guard_fa"], fine),
            "catch": _share(n["guard_caught"], problems),
        },
        "false_alarm_by_truth": {
            k: _share(n[f"guard_fa_{k}"], n[f"fine_{k}"]) for k in sorted(FINE)
        },
        "by_status": {
            "2xx": _share(n["guard_caught_2xx"], n["problems_2xx"]),
            "other": _share(n["guard_caught_other"], n["problems_other"]),
            "2xx_by_truth": dict(sorted(by_truth_2xx.items(), key=lambda kv: -kv[1])),
        },
        "status_only_baseline": {
            "rule": "2xx ok; 404, 410 error_page; 401 login; 429 rate_limit; 5xx error_page; "
            "any other status block",
            "false_alarm": _share(n["baseline_fa"], fine),
            "catch": _share(n["baseline_caught"], problems),
            "caught_by_guard_only": n["guard_only"],
            "caught_by_baseline_only": n["baseline_only"],
        },
        "rate_limit": {
            "share_of_problems": _share(n["rate_limit"], problems),
            "catch_without": _share(n["guard_caught_no_rl"], problems - n["rate_limit"]),
        },
        "exact_label": {k: _share(exact[k], exact_base[k]) for k in EXACT if exact_base[k]},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--in", dest="inp", required=True, help="the run's folder in the vault")
    ap.add_argument("--id", required=True, help="run id, battle-<date>[-rN]")
    ap.add_argument("--labels", default=None, help="default: the vault's labels.yaml")
    ap.add_argument("--out", default=str(PUBLIC_SPLITS), help="folder of the public files")
    args = ap.parse_args(argv)
    vault.require()
    files = sorted(Path(args.inp).rglob("sites/*.json"))
    sites = [json.loads(f.read_text("utf-8")) for f in files]
    labels = load_labels(Path(args.labels) if args.labels else None)
    published = Path(args.inp) / "metrics.json"
    run = json.loads(published.read_text("utf-8"))["run"] if published.is_file() else {}
    out = {
        "run": {
            "id": args.id,
            "rules_version": run.get("rules_version"),
            "source": "the run's per-site files as recorded; no page read or labelled again",
        },
        **splits(sites, labels),
    }
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{args.id}.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8")
    g, b = out["guard"]["catch"], out["status_only_baseline"]["catch"]
    print(f"{args.id}: guard caught {g['count']} of {g['base']}, ", end="")
    print(f"baseline {b['count']} of {b['base']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
