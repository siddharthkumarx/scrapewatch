"""Merge the shards of one battle run, apply the review labels, compute the metrics.

    python -m battle.metrics --in battle-out --date 2026-12-13 --id battle-2026-12-13 \
        [--gate-dir DIR] [--run-url URL] [--commit SHA] [--actions FILE]

Writes the private part to the vault (battle/vault.py): ``results/<id>/sites/<host>.json``
(copied from the shards), ``results/<id>/metrics.json`` (everything, with the disagreements),
``review/<id>/queue.json`` and ``review/<id>/pairs/<host>.yaml`` (the pairs with excerpts).
Writes the public part to ``proof/runs/<id>.json``: the same metrics without anything per
site (``public_view``). The metrics are staged and promoted through scrapewatch's own publish
gate: a run that reached fewer than ``MIN_REACHED_SHARE`` of the listed sites is held, and then
nothing is written (exit code 2). Output is counts only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

import scrapewatch
from battle import vault
from battle.rescore import reclassify
from battle.sites import CATEGORIES, load_sites
from battle.truth import ACCEPTED, FINE, PROBLEMS, REPEAT_TEXT_SHARE, accepted, redecide
from battle.unseen import block as unseen_block
from battle.unseen import hosts_read_before
from scrapewatch.checks.rules import DataRules
from scrapewatch.config import Settings
from scrapewatch.gate import PublishGate
from scrapewatch.guard.rules import bundled_rules

PUBLIC_RUNS = vault.ROOT / "proof" / "runs"
PUBLIC_RESCORED = vault.ROOT / "proof" / "rescored"
# Keys of the full metrics that name sites or quote pages: private, never in proof/runs/.
PRIVATE_KEYS = ("review_queue", "disagreements")
MIN_REACHED_SHARE = 0.7  # of the listed sites, or the run is held
# Assumed prices, as in docs/benchmarks.md (not a quote): USD per GB of wire bytes.
PRICES = {"datacenter": 0.8, "residential": 8.0}


def load_labels(path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = path or vault.labels_file()
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text("utf-8")) or {}
    out = {}
    for entry in doc.get("labels") or []:
        if entry["truth"] not in ACCEPTED and entry["truth"] != "unreachable":
            raise ValueError(f"labels.yaml: unknown truth {entry['truth']!r}")
        out[entry["key"]] = entry
    return out


def label_set(labels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """What identifies the review labels a run file was computed with (W-25).

    A count and a hash of every (key, truth) pair: two files with the same value were scored
    with the same labels, and the hash names no page. ``unsigned`` counts the labels that do
    not say who decided them and when (``by``, ``at``).
    """
    pairs = sorted((str(k), str(v.get("truth"))) for k, v in labels.items())
    digest = hashlib.sha256(json.dumps(pairs).encode("utf-8")).hexdigest()[:16]
    unsigned = sum(1 for v in labels.values() if not (v.get("by") and v.get("at")))
    return {"labels": len(pairs), "sha256": digest, "unsigned": unsigned}


def revisions(earlier: dict[str, Any], now: dict[str, Any]) -> list[dict[str, Any]]:
    """The history of a run file: one entry per time it was computed (W-25).

    A run computed for the first time has one entry. Computing a stored run again adds one,
    so the public file itself says that, when and with which label set its numbers were
    made again. A file from before this list existed counts as revision 1 with no label set.
    """
    past = list(earlier.get("revisions") or [])
    if earlier and not past:
        past = [{"revision": 1, "computed": earlier.get("computed"), "label_set": None}]
    return [*past, {"revision": len(past) + 1, **now}]


def rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


Z95 = 1.959964  # two-sided 95%
# The number of independently labelled cases every hard label should reach per run.
CASES_WANTED = {"block": 200, "challenge": 200, "captcha": 200, "empty": 200}
FINE_WANTED = 2000


def wilson(n: int, d: int, z: float = Z95) -> list[float] | None:
    """The Wilson score interval for n of d, as [low, high] (95% by default).

    Used for every rate the battle publishes: it stays inside [0, 1] and gives a useful
    upper bound when nothing was seen (0 of 645 gives [0, 0.0059]).
    """
    if not d:
        return None
    p = n / d
    centre = (p + z * z / (2 * d)) / (1 + z * z / d)
    half = z * math.sqrt(p * (1 - p) / d + z * z / (4 * d * d)) / (1 + z * z / d)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


# The configured mode (docs/battle.md, "Scoring"): what a user who gives scrapewatch the
# listing's item selector, and expects every listing page to show at least one item, is told.
CONFIGURED_ROLES = ("listing", "past_end")
CONFIGURED_WHAT = (
    "a listing page or the page past its end that answers 2xx with no item of the site's "
    "item pattern is labelled empty, on sites where the browser's read of the first listing "
    "page counted items; every other label is the guard's"
)


def expected_items(site: dict[str, Any]) -> int:
    """The items the browser counted on the site's first listing page in this run (0: none)."""
    for p in site["pages"]:
        if p["role"] == "listing" and p.get("browser"):
            return int(p["browser"].get("items") or 0)
    return 0


def first_listing(site: dict[str, Any]) -> dict[str, Any] | None:
    """The httpx read of the site's first listing page in this run."""
    for p in site["pages"]:
        if p["role"] == "listing" and p.get("httpx"):
            return dict(p["httpx"])
    return None


def selector_items(h: dict[str, Any], first: dict[str, Any] | None) -> int:
    """The items a selector for the listing's grid finds in an httpx read.

    The battle's count past the end leaves out the items a store's 404 page also links (its
    menus); when the page is the listing's first page again (the same raw count and text),
    that leaves out the grid too, and a selector would count the first page's items.
    """
    n = int(h.get("items") or 0)
    if n or first is None:
        return n
    raw, first_raw = h.get("items_raw"), first.get("items_raw")
    text, first_text = h.get("text_length_battle") or 0, first.get("text_length_battle") or 0
    if raw and raw == first_raw and abs(text - first_text) <= REPEAT_TEXT_SHARE * first_text:
        return int(raw)
    return 0


def configured_label(
    role: str, guard: str, h: dict[str, Any], expected: int, first: dict[str, Any] | None = None
) -> str:
    """The label of the configured mode: the guard's, or empty when no expected item shows."""
    status = h.get("status")
    if (
        role in CONFIGURED_ROLES
        and expected >= 1
        and guard == "ok"
        and status is not None
        and 200 <= status < 300
        and selector_items(h, first) == 0
    ):
        return "empty"
    return guard


def _mode(fa: int, fa_base: int, caught: Counter[str], base: Counter[str]) -> dict[str, Any]:
    fa_ci = wilson(fa, fa_base)
    return {
        "false_alarm": {
            "rate": rate(fa, fa_base),
            "ci95": fa_ci,
            "upper95": fa_ci[1] if fa_ci else None,
            "count": fa,
            "base": fa_base,
        },
        "catch": {
            "rate": rate(sum(caught.values()), sum(base.values())),
            "ci95": wilson(sum(caught.values()), sum(base.values())),
            "count": sum(caught.values()),
            "base": sum(base.values()),
            "by_label": {
                k: {
                    "caught": caught[k],
                    "base": n,
                    "rate": rate(caught[k], n),
                    "ci95": wilson(caught[k], n),
                }
                for k, n in sorted(base.items())
            },
        },
    }


def compute(
    sites: list[dict[str, Any]], labels: dict[str, dict[str, Any]], listed: int, skipped_terms: int
) -> dict[str, Any]:
    confusion: dict[str, Counter[str]] = defaultdict(Counter)
    caught = Counter[str]()
    base = Counter[str]()
    v_caught = Counter[str]()
    v_base = Counter[str]()
    fa = fa_base = 0
    v_fa = Counter[str]()
    v_fa_base = Counter[str]()
    pages = Counter[str](
        dict.fromkeys(
            (
                "planned",
                "read",
                "scored",
                "in_review",
                "unreachable",
                "skipped_robots",
                "not_read_after_stop",
                "truth_from_pair",
                "truth_from_review",
            ),
            0,
        )
    )
    by_cat: dict[str, Counter[str]] = defaultdict(Counter)
    by_tier: dict[str, Counter[str]] = defaultdict(Counter)
    cases = Counter[str]()
    by_role: dict[str, Counter[str]] = defaultdict(Counter)
    disagreements = []
    review = []
    reached = 0
    c_fa = 0
    c_caught = Counter[str]()
    c_pages = 0
    for s in sites:
        expected = expected_items(s)
        first = first_listing(s)
        cat = s["category"]
        tier = s.get("tier") or "public"
        planned = int(s.get("planned") or 3)
        by_cat[cat]["sites"] += 1
        by_tier[tier]["sites"] += 1
        if any(p.get("httpx") and p["httpx"].get("status") is not None for p in s["pages"]):
            reached += 1
            by_cat[cat]["reached"] += 1
            by_tier[tier]["reached"] += 1
        pages["planned"] += planned
        pages["read"] += sum(1 for p in s["pages"] if p.get("httpx"))
        pages["skipped_robots"] += sum(
            1
            for p in s["pages"]
            if not p.get("httpx") and "disallows" in (p.get("truth_rule") or "")
        )
        pages["not_read_after_stop"] += planned - len(s["pages"]) if s.get("stopped") else 0
        for p in s["pages"]:
            h = p.get("httpx")
            if not h:
                continue
            by_cat[cat]["wire_bytes"] += int(h.get("wire_bytes") or 0)
            truth = p.get("truth")
            source = "pair"
            if truth is None and p.get("review_key") in labels:
                truth = labels[p["review_key"]]["truth"]
                source = "review"
            if truth is None:
                pages["in_review"] += 1
                review.append(
                    {
                        "host": s["host"],
                        "tier": tier,
                        "category": cat,
                        "role": p["role"],
                        "key": p.get("review_key"),
                        # Not the guard's label (W-07): whoever decides the truth must not
                        # see what it would be scored against. It stays in the site file.
                    }
                )
                continue
            if truth == "unreachable":
                pages["unreachable"] += 1
                continue
            pages["scored"] += 1
            pages[f"truth_from_{source}"] += 1
            guard = h.get("label") or "error"
            confusion[truth][guard] += 1
            cases[truth] += 1
            by_role[truth][p["role"]] += 1
            by_tier[tier]["scored"] += 1
            vendor = p.get("edge") or "none"
            good = accepted(truth, guard)
            conf = configured_label(p["role"], guard, h, expected, first)
            c_pages += p["role"] in CONFIGURED_ROLES and expected >= 1
            c_good = accepted(truth, conf)
            if truth in FINE and not c_good:
                c_fa += 1
            elif truth in PROBLEMS and c_good:
                c_caught[truth] += 1
            if truth in FINE:
                fa_base += 1
                v_fa_base[vendor] += 1
                by_tier[tier]["fine"] += 1
                if not good:
                    fa += 1
                    v_fa[vendor] += 1
                    by_tier[tier]["false_alarms"] += 1
            elif truth in PROBLEMS:
                base[truth] += 1
                v_base[vendor] += 1
                by_tier[tier]["problems"] += 1
                if good:
                    caught[truth] += 1
                    v_caught[vendor] += 1
                    by_tier[tier]["caught"] += 1
            if truth == "ok" and guard == "ok" and p["role"] != "home":
                by_cat[cat]["usable_records"] += int(h.get("items") or 0)
            if not good:
                disagreements.append(
                    {
                        "host": s["host"],
                        "tier": tier,
                        "category": cat,
                        "role": p["role"],
                        "path": p["path"],
                        "truth": truth,
                        "truth_from": source,
                        "guard": guard,
                        "rule_id": (h.get("guard") or {}).get("rule_id"),
                        "edge": vendor,
                        "kind": "false_alarm" if truth in FINE else "miss",
                    }
                )
    problems = sum(base.values())
    cost = {}
    for cat in CATEGORIES:
        c = by_cat.get(cat)
        if not c:
            continue
        gb = c["wire_bytes"] / 1e9
        usable = c["usable_records"]
        cost[cat] = {
            "sites": c["sites"],
            "reached": c["reached"],
            "wire_bytes": c["wire_bytes"],
            "usable_records": usable,
            "usd_per_1000_usable": {
                k: (round(gb * price / usable * 1000, 6) if usable else None)
                for k, price in PRICES.items()
            },
        }
    return {
        "sites": {
            "listed": listed,
            "reached": reached,
            "skipped_by_terms": skipped_terms,
            "by_category": {
                k: {"listed": v["sites"], "reached": v["reached"]}
                for k, v in sorted(by_cat.items())
            },
            "by_tier": {
                k: {
                    "listed": v["sites"],
                    "reached": v["reached"],
                    "scored": v["scored"],
                    "false_alarms": v["false_alarms"],
                    "fine": v["fine"],
                    "false_alarm_ci95": wilson(v["false_alarms"], v["fine"]),
                    "caught": v["caught"],
                    "problems": v["problems"],
                    "catch_ci95": wilson(v["caught"], v["problems"]),
                }
                for k, v in sorted(by_tier.items())
            },
        },
        # No page count for the sites the Terms screen left out (W-24): they were never
        # planned, and "3 pages each" was a guess. ``sites.skipped_by_terms`` is the count.
        "pages": dict(sorted(pages.items())),
        "cases": {
            "by_truth": dict(sorted(cases.items())),
            "by_truth_and_page": {t: dict(sorted(r.items())) for t, r in sorted(by_role.items())},
            "wanted": CASES_WANTED | {"fine": FINE_WANTED},
            "fine": fa_base,
            "short": {
                k: {"have": cases[k], "wanted": n} for k, n in CASES_WANTED.items() if cases[k] < n
            }
            | ({"fine": {"have": fa_base, "wanted": FINE_WANTED}} if fa_base < FINE_WANTED else {}),
        },
        "false_alarm": {
            "rate": rate(fa, fa_base),
            "ci95": wilson(fa, fa_base),
            "upper95": fa_ci[1] if (fa_ci := wilson(fa, fa_base)) else None,
            "count": fa,
            "base": fa_base,
            "by_vendor": {
                v: {"count": v_fa[v], "base": n, "rate": rate(v_fa[v], n)}
                for v, n in sorted(v_fa_base.items())
            },
        },
        "catch": {
            "rate": rate(sum(caught.values()), problems),
            "ci95": wilson(sum(caught.values()), problems),
            "count": sum(caught.values()),
            "base": problems,
            "by_label": {
                k: {
                    "caught": caught[k],
                    "base": n,
                    "rate": rate(caught[k], n),
                    "ci95": wilson(caught[k], n),
                }
                for k, n in sorted(base.items())
            },
            "by_vendor": {
                v: {"caught": v_caught[v], "base": n, "rate": rate(v_caught[v], n)}
                for v, n in sorted(v_base.items())
            },
        },
        "confusion": {t: dict(sorted(c.items())) for t, c in sorted(confusion.items())},
        "configured": {
            "what": CONFIGURED_WHAT,
            "pages_with_expectation": c_pages,
            **_mode(c_fa, fa_base, c_caught, base),
        },
        "cost": {"prices_usd_per_gb_assumed": PRICES, "by_category": cost},
        "review_queue": review,
        "disagreements": disagreements,
    }


def gate_metrics(metrics: dict[str, Any], listed: int, gate_dir: Path, run_name: str) -> bool:
    """Stage metrics.json and promote it through scrapewatch's publish gate."""
    need = math.ceil(MIN_REACHED_SHARE * listed)
    rules = DataRules.model_validate(
        {
            "name": "battle",
            "fields": {"host": {"type": "string", "required": True}},
            "verdict": {
                "min_usable_records": need,
                "blocked_share_hold_pct": 100,
                "blocked_share_warn_pct": 100,
            },
        }
    )
    settings = Settings(name="battle")
    settings.history.path = gate_dir / "history"
    settings.report_dir = gate_dir / "reports"
    gate = PublishGate(gate_dir / "published" / "metrics.json", keep_good=3, promote_on_warn=True)
    with (
        scrapewatch.watch("battle", rules=rules, settings=settings) as w,
        gate.stage(w.run.run_id) as staging,
    ):
        for host in metrics.pop("_reached_hosts"):
            w.record_record({"host": host})
        Path(staging).write_text(json.dumps(metrics, indent=1) + "\n", "utf-8")
    promoted = gate.promote(w.run.run_id, w.verdict)
    metrics["gate"] = {
        "verdict": w.verdict.status.value,
        "reasons": list(w.verdict.reasons),
        "min_reached": need,
    }
    return bool(promoted)


def public_view(metrics: dict[str, Any]) -> dict[str, Any]:
    """The metrics without anything that names a site or quotes a page (proof/runs/)."""
    out = {k: v for k, v in metrics.items() if k not in PRIVATE_KEYS and not k.startswith("_")}
    out["review"] = {
        "queue": len(metrics.get("review_queue") or []),
        "disagreements": len(metrics.get("disagreements") or []),
    }
    return out


def counts_line(metrics: dict[str, Any]) -> str:
    """One log line of counts (Actions logs of a public repository are public)."""
    fa, c, s = metrics["false_alarm"], metrics["catch"], metrics["sites"]
    return (
        f"sites listed {s['listed']} reached {s['reached']}; "
        f"pages read {metrics['pages']['read']}; "
        f"false alarms {fa['count']} of {fa['base']}; caught {c['count']} of {c['base']}"
    )


def build_version(version: str, commit: str | None) -> str:
    """The version a run was read with, as PEP 440 says it: ``0.2.0+g1a2b3c4`` at a commit.

    The version string alone is the next release's (or the last one's) and does not say that
    the code was a commit on main; the local part names the commit (W-02 of the 11 Dec audit).
    """
    return f"{version}+g{commit[:7]}" if commit else version


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--id", required=True, help="run id, battle-<date>[-rN]")
    ap.add_argument("--date", required=True)
    ap.add_argument("--gate-dir", default="battle-gate")
    ap.add_argument("--run-url", default=None)
    ap.add_argument("--commit", default=None)
    ap.add_argument("--labels", default=None, help="default: the vault's labels.yaml")
    ap.add_argument("--public", default=str(PUBLIC_RUNS), help="folder of the public run files")
    ap.add_argument(
        "--actions", default=None, help="JSON from battle.actions: the run's Actions minutes"
    )
    ap.add_argument(
        "--redecide",
        action="store_true",
        help="decide every truth again with the current truth table (a stored run)",
    )
    ap.add_argument(
        "--rescore",
        action="store_true",
        help=(
            "score a stored run again with the current rules and truth table, reading no page: "
            "written beside the run (results/<id>/rescored-<rules>/, proof/rescored/<id>.json), "
            "never over it"
        ),
    )
    ap.add_argument(
        "--rescored-public",
        default=str(PUBLIC_RESCORED),
        help="folder of the public re-scored files",
    )
    args = ap.parse_args()
    if args.rescore:
        args.redecide = True
    vault.require()
    inp = Path(args.inp)
    out = vault.results_dir() / args.id
    sl = load_sites()
    listed = len(sl.sites)
    skipped_terms = sum(1 for s in sl.skipped if s.reason.startswith("Terms"))
    files = sorted(inp.rglob("sites/*.json"))
    sites = [json.loads(f.read_text("utf-8")) for f in files]
    rules = bundled_rules()
    relabelled = sum(reclassify(s, rules) for s in sites) if args.rescore else 0
    redecided = sum(redecide(s) for s in sites) if args.redecide else 0
    if args.rescore:
        print(f"labels given again on {relabelled} pages (rules {rules.rules_version})")
    if args.redecide:
        print(f"truth decided again on {redecided} pages")
    shards = [json.loads(f.read_text("utf-8")) for f in sorted(inp.rglob("shard-*.json"))]
    labels = load_labels(Path(args.labels) if args.labels else None)
    earlier: dict[str, Any] = {}
    if not shards and (inp / "metrics.json").exists():  # recomputing a stored run
        earlier = json.loads((inp / "metrics.json").read_text("utf-8"))["run"]
    metrics = compute(sites, labels, listed, skipped_terms)
    try:
        seen_before: set[str] | None = hosts_read_before(vault.results_dir(), args.id)
    except OSError:
        seen_before = None
    metrics["unseen"] = unseen_block(
        sites,
        seen_before,
        labels,
        lambda kept: compute(kept, labels, listed, skipped_terms),
        rescored=bool(args.rescore),
    )
    computed = datetime.now(tz=UTC).isoformat(timespec="seconds")
    reached_hosts = [
        s["host"]
        for s in sites
        if any((p.get("httpx") or {}).get("status") is not None for p in s["pages"])
    ]
    metrics = {
        "run": {
            "id": args.id,
            "date": args.date,
            "computed": computed,
            "revisions": revisions(
                {} if args.rescore else earlier,
                {"computed": computed, "label_set": label_set(labels)},
            ),
            "scrapewatch_version": (
                build_version(scrapewatch.__version__, args.commit)
                if args.rescore
                else earlier.get("scrapewatch_version")
                or build_version(scrapewatch.__version__, args.commit)
            ),
            "rules_version": (
                rules.rules_version
                if args.rescore
                else earlier.get("rules_version") or rules.rules_version
            ),
            "sites_built": sl.built.isoformat(),
            "workflow_run": args.run_url or earlier.get("workflow_run"),
            "commit": args.commit or earlier.get("commit"),
            "shards": len(shards) or earlier.get("shards"),
            "started": min((s["started"] for s in shards), default=earlier.get("started")),
            "finished": max((s["finished"] for s in shards), default=earlier.get("finished")),
            "robots_requests": sum(s.get("robots_requests", 0) for s in shards)
            or earlier.get("robots_requests"),
            "actions": (
                json.loads(Path(args.actions).read_text("utf-8"))
                if args.actions
                else earlier.get("actions")
            ),
            "labels_applied": sum(
                1
                for s in sites
                for p in s["pages"]
                if p.get("review_key") in labels and p.get("truth") is None
            ),
            **({"truth_redecided": redecided} if args.redecide else {}),
            **(
                {
                    "rescored": {
                        "of_run": args.id,
                        "rules_version_read": earlier.get("rules_version"),
                        "rules_version": rules.rules_version,
                        "labels_changed": relabelled,
                        "truth_changed": redecided,
                        "pages_read": 0,
                    }
                }
                if args.rescore
                else {}
            ),
        },
        **metrics,
        "_reached_hosts": reached_hosts,
    }
    ok = gate_metrics(metrics, listed, Path(args.gate_dir), "battle")
    print(counts_line(metrics))
    print(f"gate: {metrics['gate']['verdict']}")
    if not ok:
        print("held: the run is not published", file=sys.stderr)
        return 2
    published = Path(args.gate_dir) / "published" / "metrics.json"
    final = json.loads(published.read_text("utf-8")) | {"gate": metrics["gate"]}
    if args.rescore:
        # Beside the stored run, never over it: the run's own files stay what it measured.
        where = out / f"rescored-{rules.rules_version}"
        where.mkdir(parents=True, exist_ok=True)
        (where / "metrics.json").write_text(json.dumps(final, indent=1) + "\n", "utf-8")
        (where / "queue.json").write_text(
            json.dumps(final.get("review_queue") or [], indent=1) + "\n", "utf-8"
        )
        public = Path(args.rescored_public)
        public.mkdir(parents=True, exist_ok=True)
        (public / f"{args.id}.json").write_text(
            json.dumps(public_view(final), indent=1) + "\n", "utf-8"
        )
        return 0
    out.mkdir(parents=True, exist_ok=True)
    (out / "sites").mkdir(exist_ok=True)
    for f, site in zip(files, sites, strict=True):
        target = out / "sites" / f.name
        if args.redecide:
            target.write_text(json.dumps(site, indent=1) + "\n", "utf-8")
        elif f.resolve() != target.resolve():
            shutil.copyfile(f, target)
    (out / "metrics.json").write_text(json.dumps(final, indent=1) + "\n", "utf-8")
    review = vault.review_dir() / args.id
    review.mkdir(parents=True, exist_ok=True)
    # The pairs to label, with their excerpts (from the shards' review/ folders).
    for f in sorted(inp.rglob("review/*.yaml")):
        (review / "pairs").mkdir(exist_ok=True)
        if f.resolve() != (review / "pairs" / f.name).resolve():
            shutil.copyfile(f, review / "pairs" / f.name)
    (review / "queue.json").write_text(
        json.dumps(final.get("review_queue") or [], indent=1) + "\n", "utf-8"
    )
    public = Path(args.public)
    public.mkdir(parents=True, exist_ok=True)
    (public / f"{args.id}.json").write_text(
        json.dumps(public_view(final), indent=1) + "\n", "utf-8"
    )
    from battle.splits import splits  # here: battle.splits imports this module

    split = {"run": {"id": args.id, "rules_version": rules.rules_version}, **splits(sites, labels)}
    (public.parent / "splits").mkdir(parents=True, exist_ok=True)
    (public.parent / "splits" / f"{args.id}.json").write_text(
        json.dumps(split, indent=1) + "\n", "utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
