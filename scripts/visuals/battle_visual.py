"""Write the README's "Battle-tested on real sites" section, docs/images/battle.svg and the
table of runs in docs/battle.md.

    uv run --group visual python scripts/visuals/battle_visual.py           # write all three
    uv run --group visual python scripts/visuals/battle_visual.py --check   # differs: exit 1

Reads only committed battle runs, ``proof/runs/battle-<date>[-rN].json`` (the public,
aggregate part of each run's metrics; the weekly workflow commits them, docs/battle.md). The
README and the picture show the newest run (and the first run on the same site list, as
"before"); docs/battle.md lists every run, and scripts/visuals/proof.py writes the proof/
folder (every run with 95% intervals). Every number comes from those files; nothing is
typed in by hand. Each block is found by its heading and replaced whole.
"""

from __future__ import annotations

import json
import re
import sys
import textwrap
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "proof" / "runs"
RESCORED = ROOT / "proof" / "rescored"
SPLITS = ROOT / "proof" / "splits"
README = ROOT / "README.md"
SVG = ROOT / "docs" / "images" / "battle.svg"
README_HEADING = "## Battle-tested on real sites"
DOC = ROOT / "docs" / "battle.md"
HISTORY_HEADING = "### Runs"
HISTORY_NOTE = (
    "Written by `scripts/visuals/battle_visual.py` from `proof/runs/`; a test fails\n"
    "when this table and the committed runs differ."
)
RESCORED_HEADING = "### Re-scored stored runs"
RESCORED_NOTE = (
    "Written by `scripts/visuals/battle_visual.py` from `proof/rescored/` and `proof/runs/`;\n"
    "a test fails when this section and the committed files differ. A re-scored stored run is\n"
    "a weekly run scored again from the features it stored, with newer rules and truth table\n"
    "(`python -m battle.metrics --rescore`): no page is read again, so it is not a new battle\n"
    "run, and the run's own file stays as it was published."
)
WIDTH = 92  # the README's prose width
REPO = "https://github.com/siddharthkumarx/scrapewatch"
CATEGORY_NAMES = {
    "practice": "practice sites",
    "shopify": "Shopify stores",
    "woocommerce": "WooCommerce stores",
    "bigcommerce": "BigCommerce stores",
    "magento": "Magento stores",
    "jobs": "job boards",
    "open_data": "open-data and government portals",
    "docs": "documentation sites",
    "blog": "blogs and small publishers",
}
LABEL_NAMES = {
    "empty": "empty pages",
    "error_page": "error pages",
    "challenge": "challenges",
    "block": "blocks",
    "captcha": "captchas",
    "rate_limit": "rate limits",
    "login": "login walls",
    "consent": "consent walls",
    "redirect": "redirects",
}


def esc(text: str) -> str:
    """Text as it stands in an SVG or HTML attribute or text node."""
    return escape(text, {'"': "&quot;"})


def _key(p: Path) -> tuple[str, int]:
    m = re.fullmatch(r"battle-(\d{4}-\d{2}-\d{2})(?:-r(\d+))?", p.stem)
    assert m, p
    return m.group(1), int(m.group(2) or 1)


def runs() -> list[Path]:
    """Committed battle runs, oldest first."""
    found = [p for p in RESULTS.glob("battle-*.json") if p.is_file()]
    return sorted(found, key=_key)


def rescored() -> list[Path]:
    """Re-scored stored runs (``proof/rescored/<run>.json``), oldest run first."""
    found = [p for p in RESCORED.glob("battle-*.json") if p.is_file()]
    return sorted(found, key=_key)


def rescored_of(run: Path) -> Path | None:
    """The re-scored file of a run, when it was scored with newer rules than it ran with."""
    path = RESCORED / run.name
    if not path.is_file():
        return None
    return path if load(path)["run"]["rules_version"] != load(run)["run"]["rules_version"] else None


def load(run: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(run.read_text("utf-8"))
    return data


def pct(r: float | None) -> str:
    if r is None:
        return "n/a"
    if 0 < r * 100 < 0.1:  # a rate that is not zero never reads as 0%
        return f"{r * 100:.2f}".rstrip("0") + "%"
    s = f"{r * 100:.1f}"
    return (s[:-2] if s.endswith(".0") else s) + "%"


def day(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d:%B %Y}"


def short_day(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def _n(x: int) -> str:
    return f"{x:,}"


def categories(m: dict[str, Any]) -> str:
    by = m["sites"]["by_category"]
    order = [c for c in CATEGORY_NAMES if c in by]
    order.sort(key=lambda c: -by[c]["listed"])
    return ", ".join(f"{by[c]['listed']} {CATEGORY_NAMES[c]}" for c in order)


def alt_text(m: dict[str, Any]) -> str:
    fa, catch, pages, sites = m["false_alarm"], m["catch"], m["pages"], m["sites"]
    return (
        f"Battle run of {short_day(m['run']['date'])} on {sites['reached']} public sites: "
        f"false alarms {pct(fa['rate'])} ({fa['count']} of {fa['base']} pages that were fine), "
        f"problems caught {pct(catch['rate'])} ({catch['count']} of {catch['base']} pages "
        f"that were empty, refused or broken); {_n(pages['scored'])} pages scored, "
        f"rules {m['run']['rules_version']}."
    )


TIER_NAMES = {
    "practice": "practice sites made for testing scrapers",
    "platform": "stores on Shopify, WooCommerce, BigCommerce or Magento",
    "js": "JavaScript-heavy sites",
    "public": "public data sources and publishers",
    "protected": "sites behind a bot defence",
}
WANTED = {"block": 200, "challenge": 200, "captcha": 200, "empty": 200}
FINE_WANTED = 2000


def wilson(n: int, d: int) -> tuple[float, float] | None:
    """95% Wilson score interval (the same formula as battle.metrics.wilson)."""
    if not d:
        return None
    z = 1.959964
    p = n / d
    centre = (p + z * z / (2 * d)) / (1 + z * z / d)
    half = z * (p * (1 - p) / d + z * z / (4 * d * d)) ** 0.5 / (1 + z * z / d)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def ci(n: int, d: int) -> str:
    w = wilson(n, d)
    if w is None:
        return "n/a"
    return f"{pct(w[0]).rstrip('%')}\u2013{pct(w[1])}"


def fine_ci(n: int, d: int) -> str:
    """A false-alarm interval: two decimals under 1%, so 0.0024 reads 0.24%, not 0.2%."""
    w = wilson(n, d)
    if w is None:
        return "n/a"

    def end(r: float) -> str:
        s = f"{r * 100:.2f}" if r < 0.01 else f"{r * 100:.1f}"
        return s.rstrip("0").rstrip(".") if "." in s else s

    return f"{end(w[0])}\u2013{end(w[1])}%"


def tiers(m: dict[str, Any]) -> str:
    by = m["sites"].get("by_tier")
    if not by:
        return categories(m)
    order = [t for t in TIER_NAMES if t in by]
    return ", ".join(f"{by[t]['listed']} {TIER_NAMES[t]}" for t in order)


def first_on_list(found: list[Path], latest: Path) -> Path:
    """The first run on the same site list as ``latest`` (the run before the fixes)."""
    built = load(latest)["run"].get("sites_built")
    same = [r for r in found if load(r)["run"].get("sites_built") == built]
    return same[0] if same else found[0]


def hand_started(found: list[Path]) -> str:
    """Say so while no committed run fell on a Sunday (none was a scheduled run)."""
    sundays = [r for r in found if date.fromisoformat(load(r)["run"]["date"]).weekday() == 6]
    if sundays:
        return ""
    return f" The {len(found)} runs so far were started by hand; none was a scheduled Sunday run."


def previous_on_list(found: list[Path], run: Path) -> Path | None:
    """The run just before ``run`` on the same site list, if any."""
    built = load(run)["run"].get("sites_built")
    same = [r for r in found if load(r)["run"].get("sites_built") == built]
    i = same.index(run) if run in same else -1
    return same[i - 1] if i > 0 else None


def split_lines(run: Path, previous: Path | None) -> list[str]:
    """What the headline rates leave out (proof/splits/<run>.json, written by battle.splits)."""
    path = SPLITS / run.name
    if not path.is_file():
        return []
    s = load(path)
    base = s["status_only_baseline"]
    bc, bfa = base["catch"], base["false_alarm"]
    two, other = s["by_status"]["2xx"], s["by_status"]["other"]
    empty_2xx = s["by_status"].get("2xx_by_truth", {}).get("empty", 0)
    rl, without = s["rate_limit"]["share_of_problems"], s["rate_limit"]["catch_without"]
    exact = s["exact_label"]
    by_truth = s.get("false_alarm_by_truth") or {}
    ok, nf = by_truth.get("ok"), by_truth.get("not_found")
    lines = []
    if ok and nf:
        lines.append(
            f"- **Fine pages:** {_n(nf['base'])} of the {_n(ok['base'] + nf['base'])} were "
            "probes of a path that does not exist, where ok, error page and empty all count as "
            f"right; on the {_n(ok['base'])} pages with content, false alarms {ok['count']} "
            f"({fine_ci(ok['count'], ok['base'])}). No product, article or detail page is read."
        )
    lines += [
        "- **Beside a status-only check:** five lines that read nothing but the status code "
        "(2xx ok; 404 and 410 error page; 401 login; 429 rate limit; 5xx error page; any other "
        f"status block) catch {bc['count']} of {_n(bc['base'])} ({pct(bc['rate'])}; "
        f"{ci(bc['count'], bc['base'])}) with {bfa['count']} false alarms of "
        f"{_n(bfa['base'])}. The guard caught {base['caught_by_guard_only']} problem pages "
        f"the status code alone missed, and missed {base['caught_by_baseline_only']} it "
        "caught.",
        f"- **By status code:** problem pages with an error status, {other['count']} of "
        f"{_n(other['base'])} caught ({pct(other['rate'])}; {ci(other['count'], other['base'])})"
        f"; problem pages that answered 2xx, {two['count']} of {_n(two['base'])} "
        f"({pct(two['rate'])}; {ci(two['count'], two['base'])}). {empty_2xx} of those "
        f"{_n(two['base'])} were empty pages (most of them a listing past its last page that "
        "still answers 200): the response label alone rarely catches those; a listing's expected "
        "item count (the configured mode) or a run's row-count check is meant to.",
        f"- **Rate limits:** {rl['count']} of the {_n(rl['base'])} problem pages "
        f"({pct(rl['rate'])}) were HTTP 429, which any scraper sees; without them the guard "
        f"caught {without['count']} of {_n(without['base'])} ({pct(without['rate'])}; "
        f"{ci(without['count'], without['base'])}).",
        "- **Exact label:** a refusal counts as caught when it gets any refusal label (block, "
        "challenge, captcha or rate limit); the exact label matched for "
        + ", ".join(
            f"{LABEL_NAMES.get(k, k)} {v['count']} of {v['base']}" for k, v in exact.items()
        )
        + ".",
    ]
    m, rv = load(run), load(run)["run"]["rules_version"]
    if previous is not None and load(previous)["run"]["rules_version"] != rv:
        p = load(previous)
        gap = (date.fromisoformat(m["run"]["date"]) - date.fromisoformat(p["run"]["date"])).days
        if gap < 7:
            when = "the same day" if gap == 0 else f"{gap} days earlier"
            lines.append(
                f"- **Not yet a fresh measure:** rules {rv} were made from the misses of the run "
                f"of {day(p['run']['date'])} on the same sites, {when}, so these rates partly "
                "measure the pages the rules were fixed on. The next weekly run, read after "
                "the rules were fixed, gives the first rates the rules were not made from."
            )
    return lines


def short_note(label: str, n: int) -> str:
    want = WANTED.get(label)
    return f", under {want} cases" if want and n < want else ""


def block(run: Path, first: Path | None) -> str:
    m = load(run)
    rel = run.relative_to(ROOT).as_posix()
    fa, catch, pages, sites = m["false_alarm"], m["catch"], m["pages"], m["sites"]
    plan = (
        "up to four public pages (the home page, the listing, a path that does not exist, "
        "and the page past the last listing page on sites with pages)"
        if "by_tier" in sites
        else "up to three public pages (home, one listing, one page past the last listing page)"
    )
    by_label = sorted(catch["by_label"].items(), key=lambda kv: -kv[1]["base"])
    lines = [
        '<p align="center">',
        f'  <img src="docs/images/battle.svg" width="760" alt="{esc(alt_text(m))}">',
        "</p>",
        "",
        f"A GitHub Actions workflow scheduled for every Sunday reads {plan} on each of "
        f"{_n(sites['listed'])} sites: {tiers(m)}.{hand_started(runs())} Each page is read "
        "twice, by scrapewatch over plain httpx and by a plain browser, and the pair "
        "decides what the page truly was; scrapewatch's label is "
        "then scored against it. robots.txt is checked for every URL, one request every 2 "
        "seconds per host, and a refused host is left alone for the rest of the run. Method, "
        "truth table and rules: [docs/battle.md](docs/battle.md). Every run, with 95% "
        "intervals: [proof/](proof/).",
        "",
        f"Run of {day(m['run']['date'])}, rules {m['run']['rules_version']} "
        f"([`{rel}`]({rel}), [workflow run]({m['run']['workflow_run']})); intervals are "
        "95% Wilson intervals:",
        "",
        f"- **False alarms: {pct(fa['rate'])}** (95% interval "
        f"{fine_ci(fa['count'], fa['base'])}). {fa['count']} of "
        f"{_n(fa['base'])} pages that were fine got a problem label"
        + (
            f" (under {_n(FINE_WANTED)} fine pages)."
            if "cases" in m and fa["base"] < FINE_WANTED
            else "."
        ),
        f"- **Problems caught: {pct(catch['rate'])}** ({ci(catch['count'], catch['base'])}). "
        f"{catch['count']} of {_n(catch['base'])} pages that were empty, refused or broken got "
        "a label of the right kind"
        + (
            " ("
            + ", ".join(
                f"{LABEL_NAMES.get(k, k)} {v['caught']} of {v['base']} "
                f"({ci(v['caught'], v['base'])}"
                + (short_note(k, v["base"]) if "cases" in m else "")
                + ")"
                for k, v in by_label
            )
            + ")."
            if by_label
            else "."
        )
        + " Any refusal label counts for a refusal; how often it is the exact one is below.",
    ]
    lines += split_lines(run, previous_on_list(runs(), run))
    if "cases" in m:
        missing = [k for k in WANTED if k not in catch["by_label"]]
        if missing:
            lines.append(
                "- **Not met in this run:** "
                + ", ".join(f"{LABEL_NAMES[k]} (0 cases, under {WANTED[k]})" for k in missing)
                + "."
            )
    lines.append(
        f"- **Counted:** {_n(pages['scored'])} pages scored on {_n(sites['reached'])} of "
        f"{_n(sites['listed'])} sites reached; {pages['in_review']} pages wait for review, "
        f"{pages['skipped_robots']} were skipped by robots.txt and "
        f"{_n(pages['not_read_after_stop'])} were not read after a refusal"
        + (
            f"; Actions time {m['run']['actions']['minutes']:g} minutes."
            if (m["run"].get("actions") or {}).get("minutes") is not None
            else "."
        )
    )
    left_out = sites.get("skipped_by_terms")
    if left_out:
        # W-24 of the 11 December audit: the selection stands beside the rates it shapes.
        lines.append(
            f"- **Left out before any run:** {_n(left_out)} candidate sites whose Terms name "
            "automated access are not on the list, so every rate here describes sites that "
            "do not forbid it. Sites that forbid it may well refuse more often; no run "
            "here can say."
        )
    unseen = m.get("unseen") or {}
    if unseen.get("pages"):
        # W-07: pages no rule was fitted to, by the rule in battle/unseen.py.
        ufa, uc = unseen["false_alarm"], unseen["catch"]
        lines.append(
            f"- **On sites no earlier run had read:** false alarms {pct(ufa['rate'])} "
            f"({ufa['count']} of {_n(ufa['base'])}; {fine_ci(ufa['count'], ufa['base'])}), "
            f"problems caught {pct(uc['rate'])} ({uc['count']} of {_n(uc['base'])}; "
            f"{ci(uc['count'], uc['base'])}), on {_n(unseen['sites_new'])} sites. No rule "
            "was fitted to these pages ([the rule](battle/unseen.py))."
        )
    if first is not None and first != run:
        f = load(first)
        frel = first.relative_to(ROOT).as_posix()
        fa0, c0 = f["false_alarm"], f["catch"]

        def lab(c: dict[str, Any], k: str) -> str:
            v = c["by_label"].get(k)
            return (
                f"{v['caught']} of {v['base']} ({ci(v['caught'], v['base'])})" if v else "none met"
            )

        lines.append(
            f"- **Before the fixes it led to:** the first run on this site list, on "
            f"{day(f['run']['date'])} with rules {f['run']['rules_version']} "
            f"([`{frel}`]({frel})): false alarms {pct(fa0['rate'])} ({fa0['count']} of "
            f"{_n(fa0['base'])}; 95% interval {fine_ci(fa0['count'], fa0['base'])}), "
            "problems caught "
            f"{pct(c0['rate'])} ({c0['count']} of {_n(c0['base'])}; "
            f"{ci(c0['count'], c0['base'])}), empty pages {lab(c0, 'empty')}, redirects "
            f"{lab(c0, 'redirect')}. The problem pages differ from run to run, so the runs "
            "compare label by label: [docs/battle.md](docs/battle.md#runs) and "
            "[proof/](proof/)."
        )
    again = rescored_of(run)
    if again is not None:
        r = load(again)
        rrel = again.relative_to(ROOT).as_posix()
        rfa, rc, conf = r["false_alarm"], r["catch"], r.get("configured")
        lines.append(
            f"- **The same run re-scored with rules {r['run']['rules_version']}:** its stored "
            "features labelled again and its truths decided again with the newer rules and "
            f"truth table, no page read again ([`{rrel}`]({rrel}); a re-scored stored run, "
            f"not a new run): false alarms {pct(rfa['rate'])} ({rfa['count']} of "
            f"{_n(rfa['base'])}; 95% interval {fine_ci(rfa['count'], rfa['base'])}), "
            "problems caught "
            f"{pct(rc['count'] / rc['base'])} ({rc['count']} of {_n(rc['base'])}; "
            f"{ci(rc['count'], rc['base'])})"
            + (
                f". With the listing's item count given, as a user who knows the listing sets "
                "it (the configured mode): problems caught "
                f"{pct(conf['catch']['count'] / conf['catch']['base'])} "
                f"({conf['catch']['count']} of {_n(conf['catch']['base'])}; "
                f"{ci(conf['catch']['count'], conf['catch']['base'])}), false alarms "
                f"{pct(conf['false_alarm']['rate'])} ({conf['false_alarm']['count']} of "
                f"{_n(conf['false_alarm']['base'])}). Label by label: "
                "[docs/battle.md](docs/battle.md#re-scored-stored-runs)."
                if conf
                else ". Label by label: [docs/battle.md](docs/battle.md#re-scored-stored-runs)."
            )
        )
    return "\n".join(_wrap(line) for line in lines)


def _wrap(line: str) -> str:
    """Wrap prose at the README's width; HTML lines stay whole."""
    if not line or line.startswith(("<", " ")):
        return line
    indent = "  " if line.startswith("- ") else ""
    return textwrap.fill(
        line, WIDTH, subsequent_indent=indent, break_long_words=False, break_on_hyphens=False
    )


def history_table(found: list[Path]) -> str:
    """docs/battle.md's table of every committed run, oldest first."""
    rows = [
        HISTORY_NOTE,
        "",
        "| Run | Rules | Sites reached | Pages scored | False alarms | Problems caught "
        "| Empty pages caught | Redirects caught | Rate limits met | In review |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for run in found:
        m = load(run)
        rel = run.relative_to(ROOT).as_posix()
        fa, catch = m["false_alarm"], m["catch"]

        def caught(label: str, c: dict[str, Any] = catch) -> str:
            v = c["by_label"].get(label)
            return f"{v['caught']} of {v['base']}" if v else "none met"

        met = catch["by_label"].get("rate_limit", {}).get("base", 0)
        rows.append(
            f"| [{m['run']['id']}](../{rel}) | {m['run']['rules_version']} "
            f"| {m['sites']['reached']} of {m['sites']['listed']} | {_n(m['pages']['scored'])} "
            f"| {pct(fa['rate'])} ({fa['count']} of {_n(fa['base'])}) "
            f"| {pct(catch['rate'])} ({catch['count']} of {catch['base']}) "
            f"| {caught('empty')} | {caught('redirect')} | {met} | {m['pages']['in_review']} |"
        )
    return "\n".join(rows)


def _fa_cell(fa: dict[str, Any]) -> str:
    upper = (wilson(fa["count"], fa["base"]) or (0, 0))[1]
    return f"{fa['count']} of {_n(fa['base'])} ({pct(fa['rate'])}, upper bound {pct(upper)})"


def _catch_cell(v: dict[str, Any] | None, *, rate: bool = False) -> str:
    if not v or not v.get("base"):
        return "none met"
    n, d = v.get("caught", v.get("count", 0)), v["base"]
    head = f"{pct(n / d)}, " if rate else ""
    return f"{n} of {_n(d)} ({head}{ci(n, d)})"


def _row(name: str, before: str, after: str, configured: str | None) -> str:
    tail = f" {configured} |" if configured is not None else ""
    return f"| {name} | {before} | {after} |{tail}"


def rescored_section(found: list[Path]) -> str:
    """docs/battle.md's before and after of every re-scored stored run, label by label."""
    out = [RESCORED_NOTE]
    for again in found:
        run = RESULTS / again.name
        if not run.is_file():
            continue
        a, b = load(run), load(again)
        conf = b.get("configured")
        info = b["run"].get("rescored") or {}
        rel, rrel = run.relative_to(ROOT).as_posix(), again.relative_to(ROOT).as_posix()
        out += [
            "",
            f"#### {a['run']['id']}: rules {a['run']['rules_version']}, re-scored with "
            f"{b['run']['rules_version']}",
            "",
            _wrap(
                f"As published: [`{rel}`](../{rel}). Re-scored: [`{rrel}`](../{rrel}), "
                f"{info.get('labels_changed', 0)} labels and {info.get('truth_changed', 0)} "
                f"truths changed, {info.get('pages_read', 0)} pages read. Intervals are 95% "
                "Wilson intervals."
            ),
            "",
            f"| | As published ({a['run']['rules_version']}) | Re-scored "
            f"({b['run']['rules_version']}) |" + (" Re-scored, configured mode |" if conf else ""),
            "|---|---|---|" + ("---|" if conf else ""),
        ]

        out.append(
            _row(
                "Pages scored",
                _n(a["pages"]["scored"]),
                _n(b["pages"]["scored"]),
                _n(b["pages"]["scored"]) if conf else None,
            )
        )
        out.append(
            _row(
                "False alarms",
                _fa_cell(a["false_alarm"]),
                _fa_cell(b["false_alarm"]),
                _fa_cell(conf["false_alarm"]) if conf else None,
            )
        )
        out.append(
            _row(
                "Problems caught",
                _catch_cell(a["catch"], rate=True),
                _catch_cell(b["catch"], rate=True),
                _catch_cell(conf["catch"], rate=True) if conf else None,
            )
        )
        labels = [
            k for k in LABEL_NAMES if k in a["catch"]["by_label"] or k in b["catch"]["by_label"]
        ]
        for k in labels:
            out.append(
                _row(
                    LABEL_NAMES[k][0].upper() + LABEL_NAMES[k][1:] + " caught",
                    _catch_cell(a["catch"]["by_label"].get(k)),
                    _catch_cell(b["catch"]["by_label"].get(k)),
                    _catch_cell(conf["catch"]["by_label"].get(k)) if conf else None,
                )
            )
        out.append(
            _row(
                "In review",
                str(a["pages"]["in_review"]),
                str(b["pages"]["in_review"]),
                str(b["pages"]["in_review"]) if conf else None,
            )
        )
    return "\n".join(out)


def replace_section(current: str, heading: str, new_body: str, name: str) -> str:
    """Replace the body under ``heading`` up to the next heading of the same or higher level.

    Sections are found by their headings, so the public files carry no marker comments.
    """
    lines = current.split("\n")
    if heading not in lines:
        raise SystemExit(f"{name} has no heading {heading!r}")
    start = lines.index(heading)
    level = len(heading.split(" ", 1)[0])
    end = start + 1
    while end < len(lines):
        mark = lines[end].split(" ", 1)[0]
        if mark and set(mark) == {"#"} and len(mark) <= level:
            break
        end += 1
    return "\n".join([*lines[: start + 1], "", new_body, "", *lines[end:]])


def readme_text(current: str, new_block: str) -> str:
    return replace_section(current, README_HEADING, new_block, "README.md")


def docs_text(current: str, table: str, again: str | None = None) -> str:
    text = replace_section(current, HISTORY_HEADING, table, "docs/battle.md")
    if again is not None:
        text = replace_section(text, RESCORED_HEADING, again, "docs/battle.md")
    return text


def svg(run: Path) -> str:
    import svgkit as k

    m = load(run)
    fa, catch = m["false_alarm"], m["catch"]
    w, pad = 1000, 40
    c = k.Canvas(w, 640, title="", desc="", duration=8.0)
    c.add(
        c.text(
            pad,
            78,
            "Battle-tested on real sites",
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
            f"{short_day(m['run']['date'])} · {_n(m['pages']['scored'])} pages · "
            f"{m['sites']['reached']} sites · rules {m['run']['rules_version']}",
            size=30,
            fill=k.MUTED,
            bg=k.CANVAS,
        )
    )
    cards = [
        (
            "False alarms",
            pct(fa["rate"]),
            f"{fa['count']} of {_n(fa['base'])} fine pages · 95% at most "
            f"{pct((wilson(fa['count'], fa['base']) or (0, 0))[1])}",
            k.CHANGE,
            fa["rate"] or 0.0,
        ),
        (
            "Problems caught",
            pct(catch["rate"]),
            f"{catch['count']} of {_n(catch['base'])} problem pages · 95% "
            f"{ci(catch['count'], catch['base'])}",
            k.ACCENT,
            catch["rate"] or 0.0,
        ),
    ]
    y = 160
    bar_w = w - 2 * pad - 60
    for i, (name, value, sub, colour, share) in enumerate(cards):
        cy = y + i * 220
        at = 0.4 + i * 1.6
        c.add(c.card(pad, cy, w - 2 * pad, 196))
        c.add(c.text(pad + 30, cy + 58, name, size=30, weight=700, fill=k.BODY))
        c.group(
            [c.text(w - pad - 30, cy + 62, value, size=48, weight=800, fill=k.HEAD, anchor="end")],
            c.appear(at + 1.0),
        )
        c.add(
            f'<rect x="{pad + 30}" y="{cy + 92}" width="{bar_w}" height="22" rx="11" '
            f'fill="{k.CANVAS}"/>'
        )
        fill_w = max(bar_w * share, 22)
        grow = c.anim(
            [
                (0, "transform:scaleX(0)"),
                (at, "transform:scaleX(0)"),
                (at + 1.0, "transform:scaleX(1)"),
            ]
        )
        c.add(
            f'<rect class="{grow}" style="transform-origin:{pad + 30}px 0;transform-box:view-box" '
            f'x="{pad + 30}" y="{cy + 92}" width="{fill_w:.1f}" height="22" rx="11" '
            f'fill="{colour}"/>'
        )
        c.add(c.text(pad + 30, cy + 162, sub, size=30, fill=k.MUTED))
    c.height = y + 2 * 220 + pad - 24
    c.title = "scrapewatch battle run on real public sites"
    c.desc = alt_text(m)
    return c.render()


def main(argv: list[str]) -> int:
    import proof

    found = runs()
    if not found:
        print("no committed battle run under proof/runs/", file=sys.stderr)
        return 1
    latest = found[-1]
    first = first_on_list(found, latest)
    current = README.read_text("utf-8")
    wanted = readme_text(current, block(latest, first))
    doc = DOC.read_text("utf-8")
    doc_wanted = docs_text(doc, history_table(found), rescored_section(rescored()))
    if "--check" in argv:
        if wanted != current or doc_wanted != doc or proof.main(["--check"]):
            print("a battle block is not what metrics.json says", file=sys.stderr)
            return 1
        return 0
    proof.main([])
    README.write_text(wanted, "utf-8")
    DOC.write_text(doc_wanted, "utf-8")
    SVG.write_text(svg(latest), "utf-8")
    print(f"README.md and {SVG.relative_to(ROOT)} from {latest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
