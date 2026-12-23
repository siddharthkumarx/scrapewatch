"""Run the factory's pages and files through scrapewatch and score the answers.

Pages go through ``Watch.record_response``, the path every integration uses; files go through
the ``scrapewatch check`` command with ``--promote-to``, the publish gate. Nothing here
changes an answer: the tables say what scrapewatch said and what was true.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from click.testing import CliRunner

from scrapewatch import classify
from scrapewatch.cli.main import main as cli_main
from scrapewatch.config import Settings
from scrapewatch.models import BAD_LABELS
from scrapewatch.runtime import watch

from . import files as ff
from .pages import PageCase

_BAD = frozenset(label.value for label in BAD_LABELS)
VERDICT_BY_EXIT = {0: "pass", 1: "warn", 2: "hold", 3: "error"}


# --- pages ---------------------------------------------------------------------------------


@dataclass
class PageResult:
    """What the guard said about one page."""

    case: PageCase
    label: str
    rule_id: str | None
    seconds: float
    direct_label: str  # the same response through classify(), without a Watch

    @property
    def flagged(self) -> bool:
        """True when the label counts as a problem page (``BAD_LABELS``)."""
        return self.label in _BAD

    @property
    def right_kind(self) -> bool:
        """True when the label is one of the labels that fit the page."""
        return self.label in self.case.accept

    @property
    def exact(self) -> bool:
        """True when the label is the one that names the page exactly."""
        return self.label == self.case.truth


def run_pages(cases: Iterable[PageCase], workdir: Path) -> list[PageResult]:
    """Record every page in one run of a Watch and collect the labels."""
    out: list[PageResult] = []
    settings = Settings(name="factory", history={"path": workdir / "pages-history"})
    with watch(settings=settings) as w:
        for case in cases:
            t0 = time.perf_counter()
            event = w.record_response(
                case.url,
                status=case.status,
                headers=case.headers,
                body=case.body,
                final_url=case.final_url,
                elapsed_ms=case.elapsed_ms,
            )
            seconds = time.perf_counter() - t0
            direct = classify(
                status=case.status, headers=case.headers, body=case.body, url=case.url,
                final_url=case.final_url,
            )  # fmt: skip
            label = event.guard.label.value if event is not None else "monitor-failed"
            rule = event.guard.rule_id if event is not None else None
            out.append(PageResult(case, label, rule, seconds, direct.label.value))
    return out


# --- files ---------------------------------------------------------------------------------


@dataclass
class FileResult:
    """What the publish gate did with one file."""

    case: ff.FileCase
    verdict: str  # pass | warn | hold | error
    published: bool  # the file went live
    named: list[str] = field(default_factory=list)  # defects whose cause the run names
    reasons: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    seconds: float = 0.0
    rows: int = 0
    history_verdicts: list[str] = field(default_factory=list)  # of the earlier days' runs

    @property
    def false_alarm(self) -> bool:
        """A good file that was not told it is fine.

        A feed with a standing flaw (two empty titles under rules that require a title) is
        right to warn; holding it is the false alarm.
        """
        if not self.case.good:
            return False
        if self.case.history == "flawed":
            return self.verdict not in ("pass", "warn")
        return self.verdict != "pass"

    @property
    def exact(self) -> bool:
        """Good file passed, or every defect of a bad file was named."""
        if self.case.good:
            return self.verdict == "pass"
        return set(self.named) == set(self.case.defects)


def _check(args: Sequence[str]) -> tuple[int, str]:
    result = CliRunner().invoke(cli_main, list(args), catch_exceptions=True)
    text = result.output
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        text += f"\n{type(result.exception).__name__}: {result.exception}"
        return 3, text
    return int(result.exit_code), text


def _build_history(case: ff.FileCase, root: Path) -> Path:
    """A directory with the rules, the history of the earlier days and the live file.

    The earlier days are good files (with two empty titles each for a "flawed" feed); what
    scrapewatch said about each is kept in ``verdicts.json``.
    """
    key = "-".join(str(p) for p in ff.history_key(case))
    base = root / "histories" / key
    if base.exists():
        return base
    base.mkdir(parents=True)
    rules = base / "rules.yml"
    rules.write_text(ff.RULES_TEXT[case.rules], encoding="utf-8")
    verdicts = []
    for day_file in ff.history_files(case, base / "days"):
        code, _text = _check(
            ["check", str(day_file), "--rules", str(rules), "--history", str(base / "history"),
             "--promote-to", str(base / "live" / day_file.name)]
        )  # fmt: skip
        verdicts.append(VERDICT_BY_EXIT.get(code, "error"))
    (base / "verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
    shutil.rmtree(base / "days", ignore_errors=True)
    return base


def run_file(case: ff.FileCase, root: Path, *, big: int = ff.BIG_ROWS) -> FileResult:
    """Check one file against its history, as the CLI does, and see what went live."""
    base = _build_history(case, root)
    work = root / "cases" / case.id
    shutil.copytree(base, work)
    path = ff.build_file(case, work / "new", big=big)
    live = work / "live" / path.name
    summary = work / "run.json"
    t0 = time.perf_counter()
    code, text = _check(
        ["check", str(path), "--rules", str(work / "rules.yml"), "--history",
         str(work / "history"), "--promote-to", str(live), "--json", str(summary)]
    )  # fmt: skip
    seconds = time.perf_counter() - t0
    verdict = VERDICT_BY_EXIT.get(code, "error")
    published = live.exists() and live.read_bytes() == path.read_bytes()
    result = FileResult(case, verdict, published, seconds=seconds)
    result.history_verdicts = json.loads((work / "verdicts.json").read_text(encoding="utf-8"))
    said: list[str] = []
    if summary.exists() and verdict != "error":
        run: dict[str, Any] = json.loads(summary.read_text(encoding="utf-8"))
        result.reasons = list(run["verdict"]["reasons"])
        result.rows = int(run["counts"]["records"])
        checks = [f["check"] for f in run.get("findings", [])]
        checks += [f["check"] for f in run.get("evidence", {}).get("findings", [])]
        result.checks = sorted(set(checks))
        said = result.checks + result.reasons
    else:
        result.reasons = [line for line in text.splitlines() if line.strip()][-2:]
        said = ["read error", *result.reasons]
    for defect in case.defects:
        if any(mark in s for mark in ff.NAMED_BY[defect] for s in said):
            result.named.append(defect)
    shutil.rmtree(work, ignore_errors=True)
    return result


def run_files(
    cases: Iterable[ff.FileCase], workdir: Path, *, big: int = ff.BIG_ROWS
) -> list[FileResult]:
    """Run every file case."""
    return [run_file(case, workdir, big=big) for case in cases]


# --- tables --------------------------------------------------------------------------------


def _pct(part: int, whole: int) -> str:
    return f"{part / whole * 100:.1f}%" if whole else "n/a"


def _table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _shape(reason: str) -> str:
    """A verdict reason with its numbers and quoted values taken out, to group by."""
    text = re.sub(r"'[^']*'", "'...'", reason)
    text = re.sub(r"\d[\d,.]*", "N", text)
    return text[:110]


def _by_count(item: tuple[str, int]) -> tuple[int, str]:
    return (-item[1], item[0])


def page_tables(results: Sequence[PageResult]) -> str:
    """Markdown: bad pages by kind, by status and by look; good pages by kind."""
    bad = [r for r in results if not r.case.good]
    good = [r for r in results if r.case.good]

    def bad_rows(key: str) -> list[list[object]]:
        groups: dict[Any, list[PageResult]] = {}
        for r in bad:
            groups.setdefault(r.case.kind if key == "kind" else r.case.factors[key], []).append(r)
        rows: list[list[object]] = []
        for name in sorted(groups, key=str):
            g = groups[name]
            rows.append(
                [name, len(g), sum(not r.flagged for r in g), sum(r.right_kind for r in g),
                 sum(r.exact for r in g)]
            )  # fmt: skip
        rows.append(
            ["**all bad pages**", len(bad), sum(not r.flagged for r in bad),
             sum(r.right_kind for r in bad), sum(r.exact for r in bad)]
        )  # fmt: skip
        return rows

    head = ["{}", "pages", "said ok though bad", "right kind of problem", "exact label"]
    parts = [
        f"Bad pages: {len(bad)}. Said ok though bad: {sum(not r.flagged for r in bad)} "
        f"({_pct(sum(not r.flagged for r in bad), len(bad))}).",
        _table([head[0].format("kind"), *head[1:]], bad_rows("kind")),
        _table([head[0].format("status"), *head[1:]], bad_rows("status")),
        _table([head[0].format("look"), *head[1:]], bad_rows("skin")),
    ]
    groups: dict[str, list[PageResult]] = {}
    for r in good:
        groups.setdefault(r.case.kind, []).append(r)
    rows = [
        [k, len(g), sum(r.flagged for r in g), sum(r.exact for r in g)]
        for k, g in sorted(groups.items())
    ]
    rows.append(
        ["**all good pages**", len(good), sum(r.flagged for r in good),
         sum(r.exact for r in good)]
    )  # fmt: skip
    by_rule: dict[str, int] = {}
    for r in good:
        if r.flagged:
            by_rule[r.rule_id or "(no rule)"] = by_rule.get(r.rule_id or "(no rule)", 0) + 1
    by_length: dict[str, list[PageResult]] = {}
    for r in good:
        by_length.setdefault(r.case.factors["length"], []).append(r)
    parts += [
        f"Good pages: {len(good)}. Said bad though ok: {sum(r.flagged for r in good)} "
        f"({_pct(sum(r.flagged for r in good), len(good))}).",
        _table(["kind", "pages", "said bad though ok", "exact label (ok)"], rows),
        _table(
            ["length", "pages", "said bad though ok", "exact label (ok)"],
            [
                [k, len(g), sum(r.flagged for r in g), sum(r.exact for r in g)]
                for k, g in sorted(by_length.items())
            ],
        ),
        _table(
            ["rule that fired on a good page", "pages"],
            [list(kv) for kv in sorted(by_rule.items(), key=_by_count)],
        ),
    ]
    slow = max(results, key=lambda r: r.seconds)
    differ = sum(r.label != r.direct_label for r in results)
    parts.append(
        f"Slowest page: {slow.seconds * 1000:.1f} ms ({slow.case.id}, {len(slow.case.body):,} "
        f"bytes). Pages where Watch and classify() disagree: {differ}."
    )
    return "\n\n".join(parts)


def file_tables(results: Sequence[FileResult]) -> str:
    """Markdown: bad files by defect, by history and by rules; good files by kind."""
    bad = [r for r in results if not r.case.good]
    good = [r for r in results if r.case.good]

    def row(name: object, g: Sequence[FileResult]) -> list[object]:
        return [
            name, len(g), sum(r.verdict == "pass" for r in g), sum(r.verdict == "warn" for r in g),
            sum(r.verdict in ("hold", "error") for r in g), sum(r.published for r in g),
            sum(r.exact for r in g),
        ]  # fmt: skip

    head = ["{}", "files", "said ok though bad (pass)", "warn", "held", "went live",
            "cause named"]  # fmt: skip

    def by(pick: Any, label: str, only: Sequence[FileResult]) -> str:
        groups: dict[Any, list[FileResult]] = {}
        for r in only:
            for name in pick(r):
                groups.setdefault(name, []).append(r)
        rows = [row(name, groups[name]) for name in sorted(groups, key=str)]
        return _table([head[0].format(label), *head[1:]], rows)

    single = [r for r in bad if len(r.case.defects) == 1]
    parts = [
        f"Bad files: {len(bad)}. Said ok though bad (verdict pass): "
        f"{sum(r.verdict == 'pass' for r in bad)}. Went live: {sum(r.published for r in bad)}.",
        "One defect per file:\n\n" + by(lambda r: r.case.defects, "defect", single),
        "Every file with the defect (alone or with a second one):\n\n"
        + by(lambda r: r.case.defects, "defect", bad),
        by(lambda r: [r.case.history], "history", bad),
        by(lambda r: [r.case.rules], "rules", bad),
    ]
    ghead = ["{}", "files", "pass", "warn", "held", "said bad though ok"]

    def grow(name: object, g: Sequence[FileResult]) -> list[object]:
        return [name, len(g), sum(r.verdict == "pass" for r in g),
                sum(r.verdict == "warn" for r in g),
                sum(r.verdict in ("hold", "error") for r in g),
                sum(r.false_alarm for r in g)]  # fmt: skip

    def gby(pick: Any, label: str) -> str:
        groups: dict[Any, list[FileResult]] = {}
        for r in good:
            groups.setdefault(pick(r), []).append(r)
        rows = [grow(name, groups[name]) for name in sorted(groups, key=str)]
        rows.append(grow("**all good files**", good))
        return _table([ghead[0].format(label), *ghead[1:]], rows)

    alarms: dict[str, int] = {}
    for r in good:
        if r.false_alarm:
            for reason in r.reasons[:3]:
                short = _shape(reason)
                alarms[short] = alarms.get(short, 0) + 1
    parts += [
        f"Good files: {len(good)}. Said bad though ok: {sum(r.false_alarm for r in good)} "
        "(a feed with two empty titles a day is right to warn and wrong to be held).",
        gby(lambda r: r.case.kind, "kind"),
        gby(lambda r: r.case.history, "history"),
        _table(
            ["what a good file was told", "files"],
            [list(kv) for kv in sorted(alarms.items(), key=_by_count)],
        ),
    ]
    if results:
        slow = max(results, key=lambda r: r.seconds)
        parts.append(
            f"Slowest file: {slow.seconds:.1f} s ({slow.case.id}, {slow.rows:,} rows read)."
        )
    return "\n\n".join(parts)


def page_details(results: Sequence[PageResult], *, only_wrong: bool = True) -> list[dict[str, Any]]:
    """One line per page (by default only the wrong ones), for the JSON file."""
    out = []
    for r in results:
        wrong = (r.flagged if r.case.good else not r.flagged) or not r.right_kind
        if only_wrong and not wrong:
            continue
        out.append(
            {"id": r.case.id, "kind": r.case.kind, "truth": r.case.truth, "label": r.label,
             "rule": r.rule_id, "status": r.case.status, "note": r.case.note,
             "factors": r.case.factors}
        )  # fmt: skip
    return out


def file_details(results: Sequence[FileResult], *, only_wrong: bool = True) -> list[dict[str, Any]]:
    """One line per file (by default only the wrong ones), for the JSON file."""
    out = []
    for r in results:
        wrong = r.false_alarm if r.case.good else r.verdict == "pass" or r.published
        if only_wrong and not wrong:
            continue
        out.append(
            {"id": r.case.id, "kind": r.case.kind, "good": r.case.good, "verdict": r.verdict,
             "published": r.published, "named": r.named, "history": r.case.history,
             "rules": r.case.rules, "fmt": r.case.fmt, "variant": r.case.variant,
             "reasons": r.reasons[:4], "checks": r.checks}
        )  # fmt: skip
    return out
