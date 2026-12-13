"""Write the proof/ folder from the committed battle runs: README.md, history.csv, trend.svg.

    uv run --group visual python scripts/visuals/proof.py           # write all three
    uv run --group visual python scripts/visuals/proof.py --check   # differs: exit 1

One row per battle run (``proof/runs/battle-<date>[-rN].json``, oldest first):
date, rules version, sites, pages, the false-alarm rate with its 95% upper bound, the catch
rate per label with its 95% interval, the Actions minutes and a link to the run's file.
Intervals are Wilson score intervals computed from the run's own counts
(``battle.metrics.wilson``). Nothing here is typed by hand; scripts/visuals/battle_visual.py
calls this script, and the weekly workflow commits what it writes.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import battle_visual as bv  # noqa: E402

from battle.metrics import CASES_WANTED, FINE_WANTED, wilson  # noqa: E402

PROOF = ROOT / "proof"
README = PROOF / "README.md"
HISTORY = PROOF / "history.csv"
TREND = PROOF / "trend.svg"
LABELS = (
    "block",
    "challenge",
    "captcha",
    "rate_limit",
    "empty",
    "error_page",
    "login",
    "consent",
    "redirect",
)
COLUMNS = [
    "run",
    "date",
    "rules_version",
    "sites_listed",
    "sites_reached",
    "pages_scored",
    "false_alarms",
    "fine_pages",
    "false_alarm_rate",
    "false_alarm_upper95",
    "problems_caught",
    "problem_pages",
    "catch_rate",
    "catch_low95",
    "catch_high95",
    *(f"{lab}_{k}" for lab in LABELS for k in ("caught", "cases", "low95", "high95")),
    "actions_minutes",
    "results",
]


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def row(run: Path) -> dict[str, Any]:
    m = bv.load(run)
    fa, catch = m["false_alarm"], m["catch"]
    fa_ci = wilson(fa["count"], fa["base"])
    c_ci = wilson(catch["count"], catch["base"])
    out: dict[str, Any] = {
        "run": m["run"]["id"],
        "date": m["run"]["date"],
        "rules_version": m["run"]["rules_version"],
        "sites_listed": m["sites"]["listed"],
        "sites_reached": m["sites"]["reached"],
        "pages_scored": m["pages"]["scored"],
        "false_alarms": fa["count"],
        "fine_pages": fa["base"],
        "false_alarm_rate": _rate(fa["count"], fa["base"]),
        "false_alarm_upper95": fa_ci[1] if fa_ci else None,
        "problems_caught": catch["count"],
        "problem_pages": catch["base"],
        "catch_rate": _rate(catch["count"], catch["base"]),
        "catch_low95": c_ci[0] if c_ci else None,
        "catch_high95": c_ci[1] if c_ci else None,
    }
    for lab in LABELS:
        v = catch["by_label"].get(lab) or {"caught": 0, "base": 0}
        ci = wilson(v["caught"], v["base"])
        out[f"{lab}_caught"] = v["caught"]
        out[f"{lab}_cases"] = v["base"]
        out[f"{lab}_low95"] = ci[0] if ci else None
        out[f"{lab}_high95"] = ci[1] if ci else None
    actions = m["run"].get("actions") or {}
    out["actions_minutes"] = actions.get("minutes")
    out["results"] = run.relative_to(ROOT).as_posix()
    return out


def history_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r[k] is None else r[k]) for k in COLUMNS})
    return buf.getvalue()


def pct(x: float | None) -> str:
    return bv.pct(x)


def interval(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return "n/a"
    return f"{pct(low).rstrip('%')}\u2013{pct(high)}"


def label_cell(r: dict[str, Any]) -> str:
    parts = []
    for lab in LABELS:
        n = r[f"{lab}_cases"]
        if not n:
            continue
        parts.append(
            f"{bv.LABEL_NAMES[lab]} {r[f'{lab}_caught']} of {n} "
            f"({interval(r[f'{lab}_low95'], r[f'{lab}_high95'])})"
        )
    return "; ".join(parts) or "none met"


def readme(rows: list[dict[str, Any]], latest: dict[str, Any]) -> str:
    lines = [
        "# Proof: every battle run",
        "",
        "This folder is written by `scripts/visuals/proof.py` from the committed battle runs",
        "(`proof/runs/battle-*.json`) and is never edited by hand. Method, truth",
        "table and rules: [docs/battle.md](../docs/battle.md). Every interval is a 95% Wilson",
        "score interval from the run's own counts; the false-alarm column gives the rate and",
        "its 95% upper bound. The same rows, with every count, are in",
        "[history.csv](history.csv).",
        "",
        '<p align="center">',
        '  <img src="trend.svg" width="760" alt="' + bv.esc(trend_alt(rows)) + '">',
        "</p>",
        "",
        "| Run | Rules | Sites reached | Pages scored | False alarms (95% upper bound) "
        "| Problems caught (95% interval) | Caught per label (95% interval) "
        "| Actions minutes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        minutes = "not recorded" if r["actions_minutes"] is None else f"{r['actions_minutes']:g}"
        lines.append(
            f"| [{r['date']}](../{r['results']}) ({r['run']}) | {r['rules_version']} "
            f"| {r['sites_reached']:,} of {r['sites_listed']:,} | {r['pages_scored']:,} "
            f"| {pct(r['false_alarm_rate'])} ({r['false_alarms']} of {r['fine_pages']:,}; "
            f"at most {pct(r['false_alarm_upper95'])}) "
            f"| {pct(r['catch_rate'])} ({r['problems_caught']} of {r['problem_pages']:,}; "
            f"{interval(r['catch_low95'], r['catch_high95'])}) "
            f"| {label_cell(r)} | {minutes} |"
        )
    lines += rescored_lines()
    m = bv.load(ROOT / latest["results"])
    by_truth = (m.get("cases") or {}).get("by_truth") or {
        k: v["base"] for k, v in m["catch"]["by_label"].items()
    }
    fine = m["false_alarm"]["base"]
    lines += [
        "",
        f"## Cases in the newest run ({latest['date']}, {latest['run']})",
        "",
        "Each case is a page whose truth the two reads (httpx and a browser) decided, "
        "or a person labelled",
        "from the review queue. The battle wants at least "
        f"{CASES_WANTED['block']} cases of each hard label and {FINE_WANTED:,} pages that were",
        "fine in every run; a label below that is marked, not hidden.",
        "",
        "| Truth | Cases | Wanted | |",
        "|---|---|---|---|",
    ]
    for lab, want in [*CASES_WANTED.items(), ("fine", FINE_WANTED)]:
        have = fine if lab == "fine" else int(by_truth.get(lab, 0))
        name = "fine pages" if lab == "fine" else bv.LABEL_NAMES[lab]
        note = "enough" if have >= want else f"under {want:,}: {want - have:,} short"
        lines.append(f"| {name} | {have:,} | {want:,} | {note} |")
    return "\n".join(lines) + "\n"


def rescored_lines() -> list[str]:
    """The re-scored stored runs: a run's stored features scored again, no page read again."""
    found = [p for p in bv.rescored() if (bv.RESULTS / p.name).is_file()]
    if not found:
        return []
    lines = [
        "",
        "## Re-scored stored runs",
        "",
        "A re-scored stored run is a committed run scored again from the features it stored,",
        "with newer rules and truth table (`python -m battle.metrics --rescore`). No page is",
        "read again, so it is not a new battle run; the run's own file above stays as it was",
        "published. The configured mode gives the guard the listing's item count, as a user",
        "who knows the listing sets it ([docs/battle.md](../docs/battle.md#scoring)).",
        "",
        "| Run | Rules: published, re-scored | Pages scored | False alarms (95% upper bound) "
        "| Problems caught (95% interval) | Configured mode: caught (95% interval) "
        "| Labels, truths changed |",
        "|---|---|---|---|---|---|---|",
    ]
    for again in found:
        a, b = bv.load(bv.RESULTS / again.name), bv.load(again)
        fa, c, conf = b["false_alarm"], b["catch"], b.get("configured")
        info = b["run"].get("rescored") or {}
        upper = (bv.wilson(fa["count"], fa["base"]) or (0, 0))[1]
        configured = (
            f"{pct(conf['catch']['count'] / conf['catch']['base'])} ({conf['catch']['count']} of "
            f"{conf['catch']['base']:,}; {bv.ci(conf['catch']['count'], conf['catch']['base'])})"
            if conf
            else "not scored"
        )
        rel = again.relative_to(ROOT).as_posix()
        lines.append(
            f"| [{b['run']['date']}](../{rel}) ({b['run']['id']}) "
            f"| {a['run']['rules_version']}, {b['run']['rules_version']} "
            f"| {b['pages']['scored']:,} "
            f"| {pct(fa['rate'])} ({fa['count']} of {fa['base']:,}; at most {pct(upper)}) "
            f"| {pct(c['count'] / c['base'])} ({c['count']} of {c['base']:,}; "
            f"{bv.ci(c['count'], c['base'])}) "
            f"| {configured} "
            f"| {info.get('labels_changed', 0)}, {info.get('truth_changed', 0)} |"
        )
    return lines


def trend_alt(rows: list[dict[str, Any]]) -> str:
    last = rows[-1]
    return (
        f"Battle runs from {bv.short_day(rows[0]['date'])} to {bv.short_day(last['date'])}: "
        f"false alarms {pct(last['false_alarm_rate'])} in the newest run (95% upper bound "
        f"{pct(last['false_alarm_upper95'])}), problems caught {pct(last['catch_rate'])} "
        f"(95% interval {interval(last['catch_low95'], last['catch_high95'])}), "
        f"{len(rows)} runs."
    )


def trend_svg(rows: list[dict[str, Any]]) -> str:
    import svgkit as k

    w, pad = 1000, 40
    c = k.Canvas(w, 900, title="", desc="", duration=8.0)
    c.add(
        c.text(
            pad,
            78,
            "Battle runs, one by one",
            size=40,
            weight=800,
            fill=k.HEAD,
            bg=k.CANVAS,
            heading=True,
        )
    )
    c.add(
        c.text(
            pad,
            124,
            f"{len(rows)} runs · {bv.short_day(rows[0]['date'])} to "
            f"{bv.short_day(rows[-1]['date'])} · 95% intervals",
            size=30,
            fill=k.MUTED,
            bg=k.CANVAS,
        )
    )
    panels = [
        ("False alarms", "false_alarm_rate", None, "false_alarm_upper95", k.CHANGE),
        ("Problems caught", "catch_rate", "catch_low95", "catch_high95", k.ACCENT),
    ]
    n = len(rows)
    y0, ph = 160, 340
    step_t = 4.0 / max(n, 1)
    for i, (name, key, lo_key, hi_key, colour) in enumerate(panels):
        cy = y0 + i * (ph + 24)
        c.add(c.card(pad, cy, w - 2 * pad, ph))
        last = rows[-1]
        value = pct(last[key])
        band = (
            f"at most {pct(last[hi_key])}"
            if lo_key is None
            else interval(last[lo_key], last[hi_key])
        )
        c.add(c.text(pad + 30, cy + 56, name, size=30, weight=700, fill=k.BODY))
        c.add(c.text(w - pad - 30, cy + 60, value, size=44, weight=800, fill=k.HEAD, anchor="end"))
        c.add(c.text(w - pad - 30, cy + ph - 26, band, size=30, fill=k.MUTED, anchor="end"))
        top = max([r[hi_key] or 0.0 for r in rows] + [0.01])
        scale_max = 1.0 if lo_key is not None else min(1.0, top * 1.25)
        c.add(c.text(pad + 30, cy + ph - 26, f"scale 0 to {pct(scale_max)}", size=30, fill=k.MUTED))
        gx0, gx1 = pad + 60, w - pad - 60
        gy0, gy1 = cy + 90, cy + ph - 80
        c.add(
            f'<line x1="{gx0}" y1="{gy1}" x2="{gx1}" y2="{gy1}" stroke="{k.BORDER}" '
            f'stroke-width="2"/>'
        )

        def x_at(j: int, gx0: float = gx0, gx1: float = gx1) -> float:
            return gx0 + (gx1 - gx0) * (j / (n - 1) if n > 1 else 0.5)

        def y_at(v: float, gy0: float = gy0, gy1: float = gy1, top: float = scale_max) -> float:
            return gy1 - (gy1 - gy0) * (v / top if top else 0.0)

        pts = []
        for j, r in enumerate(rows):
            v = r[key]
            if v is None:
                continue
            x, y = x_at(j), y_at(v)
            pts.append(f"{x:.1f},{y:.1f}")
            lo = 0.0 if lo_key is None else (r[lo_key] or 0.0)
            hi = r[hi_key] or 0.0
            at = 0.4 + j * step_t
            c.group(
                [
                    f'<line x1="{x:.1f}" y1="{y_at(lo):.1f}" x2="{x:.1f}" y2="{y_at(hi):.1f}" '
                    f'stroke="{colour}" stroke-width="6" stroke-linecap="round" opacity="0.35"/>',
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{colour}"/>',
                ],
                c.appear(at),
            )
        if len(pts) > 1:
            c.group(
                [
                    f'<polyline points="{" ".join(pts)}" fill="none" stroke="{colour}" '
                    f'stroke-width="3"/>'
                ],
                c.appear(0.4 + n * step_t),
            )
    c.height = y0 + 2 * (ph + 24) + pad - 24
    c.title = "scrapewatch battle runs with 95% intervals"
    c.desc = trend_alt(rows)
    return c.render()


def build(*, picture: bool = True) -> dict[Path, str]:
    """The three files; ``picture=False`` leaves out trend.svg (it needs the visual group)."""
    found = bv.runs()
    rows = [row(r) for r in found]
    files = {HISTORY: history_csv(rows), README: readme(rows, rows[-1])}
    if picture:
        files[TREND] = trend_svg(rows)
    return files


def main(argv: list[str]) -> int:
    files = build(picture="--no-picture" not in argv)
    if "--check" in argv:
        stale = [p for p, text in files.items() if not p.exists() or p.read_text("utf-8") != text]
        for p in stale:
            print(f"{p.relative_to(ROOT)} is not what the committed runs say", file=sys.stderr)
        return 1 if stale else 0
    PROOF.mkdir(exist_ok=True)
    for p, text in files.items():
        p.write_text(text, "utf-8")
    print("proof/ from", len(bv.runs()), "runs")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
