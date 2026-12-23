"""Batch checks: the whole run against the baseline (docs/architecture.md section 8.2).

:class:`BatchStats` takes records one at a time and keeps only what the checks need (counts,
field statistics, value hashes, currency mismatches), so a run never has to hold its records.
"""

from __future__ import annotations

import bisect
import math
import re
import statistics
from collections.abc import Iterable
from typing import Any

from scrapewatch.checks.rules import DataRules, unit_fields
from scrapewatch.clean.text import looks_mis_decoded
from scrapewatch.history.baselines import Baseline
from scrapewatch.history.stats import (
    TOP_VALUES,
    VALUE_MARK,
    StatsAccumulator,
    value_hash,
    value_mark,
)
from scrapewatch.models import (
    Finding,
    FindingEvidence,
    FindingScope,
    FixEvidence,
    Record,
    RecordEvidence,
    Severity,
)
from scrapewatch.redact import redact_url

SHOWN_TEXT_MAX = 200  # characters kept of one shown string
# Stored with a run's value hashes: which fields the hashes leave out. No record key holds a
# NUL, so the name cannot meet one.
IGNORED_FIELDS_KEY = "\x00changed_share.ignore"
PSI_FLOOR = 0.005  # 0.5% floor on both shares, so empty bins do not give infinite PSI


# A value that starts like an HTML document (see ``BatchRules.markup_warn_pct``). At its
# start only: a headline about the <title> tag is a headline.
_PAGE_RE = re.compile(
    r"\s*(?:<!doctype\s+html|<html[\s>]|<head[\s>]|<title[\s>]|<body[\s>])", re.IGNORECASE
)
MIN_KEYS = 20  # keys a run and the run before must hold for their overlap to be judged
KEYLESS_SHARED_PCT = 50.0  # rules without a key: rows the last two runs must have shared


def psi(actual_shares: list[float], baseline_shares: list[float]) -> float:
    """Population stability index: sum of (a - b) * ln(a / b), with 0.5% floors on a and b."""
    total = 0.0
    for a, b in zip(actual_shares, baseline_shares, strict=True):
        a = max(a, PSI_FLOOR)
        b = max(b, PSI_FLOOR)
        total += (a - b) * math.log(a / b)
    return total


def shown_value(value: Any) -> Any:
    """A value as the report may show it: URLs redacted, long text cut, containers summarised."""
    if isinstance(value, str):
        if value.startswith(("http://", "https://", "//")):
            value = redact_url(value)
        return value if len(value) <= SHOWN_TEXT_MAX else value[: SHOWN_TEXT_MAX - 1] + "…"
    if isinstance(value, (dict, list)):
        text = repr(value)
        return text if len(text) <= SHOWN_TEXT_MAX else text[: SHOWN_TEXT_MAX - 1] + "…"
    return value


class EvidenceKeeper:
    """Counts record findings and fixes by kind and keeps the first few values of each."""

    def __init__(self, keep_values: int = 3) -> None:
        """Keep at most ``keep_values`` values per kind (0 keeps counts only)."""
        self.keep_values = keep_values
        self.findings: dict[tuple[str, str | None, Severity], FindingEvidence] = {}
        self.fixes: dict[tuple[str, str], FixEvidence] = {}

    def add(self, record: Record) -> None:
        """Account the findings and fixes of one record."""
        for f in record.findings:
            key = (f.check, f.field, f.severity)
            item = self.findings.get(key)
            if item is None:
                item = FindingEvidence(check=f.check, field=f.field, severity=f.severity)
                self.findings[key] = item
            item.count += 1
            if f.observed is not None and len(item.values) < self.keep_values:
                item.values.append(shown_value(f.observed))
        for fix in record.fixes:
            fkey = (fix.normalizer, fix.field)
            fs = self.fixes.get(fkey)
            if fs is None:
                fs = self.fixes[fkey] = FixEvidence(normalizer=fix.normalizer, field=fix.field)
            fs.count += 1
            if len(fs.values) < self.keep_values:
                fs.values.append(
                    {"before": shown_value(fix.before), "after": shown_value(fix.after)}
                )

    def result(self) -> RecordEvidence:
        """Evidence ordered by severity (hold first), then count."""
        rank = {Severity.HOLD: 0, Severity.WARN: 1, Severity.INFO: 2}
        findings = sorted(
            self.findings.values(), key=lambda s: (rank[s.severity], -s.count, s.check)
        )
        fixes = sorted(self.fixes.values(), key=lambda s: (-s.count, s.normalizer, s.field))
        return RecordEvidence(findings=findings, fixes=fixes)


def bin_shares(values: list[float], edges: list[float]) -> list[float]:
    """Share of values in each baseline bin (values outside go to the end bins)."""
    bins = len(edges) - 1
    counts = [0] * bins
    for v in values:
        idx = bisect.bisect_right(edges, v) - 1
        counts[min(max(idx, 0), bins - 1)] += 1
    n = len(values)
    return [c / n for c in counts] if n else [0.0] * bins


def breaks_a_rule(record: Record) -> bool:
    """True for a record with a finding that says a rule of the user's is broken.

    A value a normalizer would not guess at (``clean.*``: a price range in an optional
    field) is a flag with a limit of its own (``verdict.flag_rate_warn_pct``), not a broken
    rule, and neither is the type finding that follows from it in a record that stays
    usable: the value it left behind is still text. In a required field that same value
    makes the record unusable, and counts.
    """
    flagged = {f.field for f in record.findings if f.check.startswith("clean.")}
    for f in record.findings:
        if f.severity == Severity.INFO or f.check.startswith("clean."):
            continue
        if f.check == "field.type" and f.field in flagged and record.usable:
            continue
        return True
    return False


# A field whose name says it keeps the page it was read from: markup is its value.
_MARKUP_FIELD_RE = re.compile(r"(?:^|[_-])(?:html|markup|page_source|raw)$|html$", re.IGNORECASE)


class BatchStats:
    """What batch checks need from a run's records, accumulated one record at a time."""

    def __init__(self, rules: DataRules | None = None) -> None:
        """Start empty; ``rules`` tells which currency fields to watch."""
        self.rules = rules
        self.records = 0
        self.usable = 0
        self.duplicates = 0
        self.schema_invalid = 0
        self.flagged_records = 0
        self.rule_breaking = 0  # records with a finding above info that is no cleaning flag
        self.stats = StatsAccumulator()
        self.value_hashes: dict[str, str] = {}
        self.unchanged_keys: set[str] = set()  # from unchanged pages: not in changed share
        ignore = rules.batch.changed_share.ignore if rules is not None else []
        self.hash_ignore = frozenset(ignore)
        self.keyless = rules is not None and not rules.key
        if self.hash_ignore:
            self.value_hashes[IGNORED_FIELDS_KEY] = ",".join(sorted(self.hash_ignore))
        self.currency_checked = 0
        self.currency_mismatches = 0
        self.currency_values: list[Any] = []
        self.evidence = EvidenceKeeper(rules.keep_values if rules is not None else 3)

    def add(self, record: Record) -> None:
        """Account one checked record."""
        self.records += 1
        self.evidence.add(record)
        if record.usable:
            self.usable += 1
        checks = {f.check for f in record.findings}
        if "dup.repeat" in checks:
            self.duplicates += 1
        if "schema.invalid" in checks:
            self.schema_invalid += 1
        if any(c.startswith("clean.") for c in checks):
            self.flagged_records += 1
        if record.findings and breaks_a_rule(record):
            self.rule_breaking += 1
        self.stats.add(record.data)
        if record.dedupe_key and record.usable:
            data = record.data
            if self.hash_ignore:
                data = {k: v for k, v in data.items() if k not in self.hash_ignore}
            self.value_hashes.setdefault(record.dedupe_key, value_hash(data))
            if record.unchanged:
                self.unchanged_keys.add(record.dedupe_key)
        elif self.keyless and record.usable:
            # Rules without a key: the row is its own key, so that the next run can tell how
            # many of its rows this run had (batch.new_keys, batch.old_copy).
            data = record.data
            if self.hash_ignore:
                data = {k: v for k, v in data.items() if k not in self.hash_ignore}
            self.value_hashes.setdefault(value_hash(data), "")
        rule = self.rules.batch.currency if self.rules is not None else None
        if rule is not None:
            value = record.data.get(rule.field)
            if value is not None and value != "":
                self.currency_checked += 1
                conflict = any(
                    f.check.endswith(".extra_conflict") and f.field == rule.field
                    for f in record.findings
                )
                outside = rule.expected is not None and value not in rule.expected
                if conflict or outside:
                    self.currency_mismatches += 1
                    if len(self.currency_values) < 3:
                        self.currency_values.append(value)

    @classmethod
    def from_records(cls, records: Iterable[Record], rules: DataRules | None) -> BatchStats:
        """Accumulate a list of records."""
        out = cls(rules)
        for rec in records:
            out.add(rec)
        return out


def _pct(x: float) -> str:
    return f"{x:.1f}%"


def _num(x: float) -> str:
    return f"{x:,.4g}" if abs(x) < 1e6 else f"{x:,.0f}"


def batch_findings(
    batch: BatchStats, rules: DataRules, baseline: Baseline, *, run_id: str
) -> list[Finding]:
    """Every batch check of section 8.2 (info only, apart from absolute rules, without baseline)."""
    out: list[Finding] = []

    def add(check: str, sev: Severity, msg: str, **kw: Any) -> None:
        out.append(
            Finding(
                run_id=run_id,
                scope=FindingScope.BATCH,
                check=check,
                severity=sev,
                message=msg,
                **kw,
            )
        )

    b = rules.batch
    n = batch.records
    results = batch.stats.result()
    hide = rules.keep_values == 0  # no record value in a message or among the findings

    # Checks that need no history.
    if b.row_count.min_rows is not None and n < b.row_count.min_rows:
        add(
            "batch.row_count",
            Severity.HOLD,
            f"Row count {n} is below the minimum of {b.row_count.min_rows}.",
            observed=n,
            expected={"min_rows": b.row_count.min_rows},
        )
    for name, frule in rules.fields.items():
        if frule.coverage_hold_below_pct is None or n == 0:
            continue
        cov = results[name].coverage * 100 if name in results else 0.0
        if cov < frule.coverage_hold_below_pct:
            add(
                "batch.coverage",
                Severity.HOLD,
                f"Only {_pct(cov)} of records have {name}; at least "
                f"{frule.coverage_hold_below_pct:g}% are required.",
                field=name,
                observed=round(cov, 4),
                expected={"coverage_hold_below_pct": frule.coverage_hold_below_pct},
            )
    if n:
        dup_pct = batch.duplicates / n * 100
        sev = None
        if b.duplicates_hold_pct is not None and dup_pct > b.duplicates_hold_pct:
            sev = Severity.HOLD
        elif dup_pct > b.duplicates_warn_pct:
            sev = Severity.WARN
        if sev is not None:
            add(
                "batch.duplicates",
                sev,
                f"{batch.duplicates} records ({_pct(dup_pct)}) were duplicates.",
                observed=round(dup_pct, 4),
                expected={"warn_pct": b.duplicates_warn_pct, "hold_pct": b.duplicates_hold_pct},
            )
    if b.currency is not None and batch.currency_checked:
        share = batch.currency_mismatches / batch.currency_checked * 100
        if share > b.currency.hold_mismatch_pct:
            add(
                "batch.currency",
                Severity.HOLD,
                f"{batch.currency_mismatches} records ({_pct(share)}) have a currency that "
                f"disagrees with the price or is not one of {b.currency.expected}; "
                f"the limit is {b.currency.hold_mismatch_pct:g}%.",
                field=b.currency.field,
                observed=batch.currency_values,
                expected=b.currency.expected,
            )

    # Text that was read in the wrong encoding, in any field: needs no history and no rule.
    if n:
        for name in sorted(batch.stats.string_fields()):
            strings = batch.stats.strings(name)
            bad = {v: c for v, c in strings.items() if looks_mis_decoded(v)}
            share = sum(bad.values()) / sum(strings.values()) * 100 if bad else 0.0
            if share > b.encoding_warn_pct:
                worst = sorted(bad, key=lambda v: (-bad[v], v))[:3]
                such = "" if hide else f" (e.g. {', '.join(repr(shown_value(v)) for v in worst)})"
                add(
                    "batch.encoding",
                    Severity.WARN,
                    f"{_pct(share)} of {name} values look like text read in the wrong "
                    f"encoding{such}.",
                    field=name,
                    observed=len(bad) if hide else [shown_value(v) for v in worst],
                    expected={"encoding_warn_pct": b.encoding_warn_pct},
                )

    # A web page where a value belongs, in any field: needs no history and no rule.
    if n and b.markup_warn_pct is not None:
        for name in sorted(batch.stats.string_fields()):
            if _MARKUP_FIELD_RE.search(name):
                continue  # "html", "body_html", "raw": the page is what this field keeps
            strings = batch.stats.strings(name)
            pages = sum(c for v, c in strings.items() if _PAGE_RE.match(v))
            share = pages / n * 100
            if share > b.markup_warn_pct:
                add(
                    "batch.markup",
                    Severity.WARN,
                    f"{_pct(share)} of records hold a web page in {name} (a value that "
                    "starts like an HTML document): was an error page kept as the value?",
                    field=name,
                    observed=round(share, 4),
                    expected={"markup_warn_pct": b.markup_warn_pct},
                )

    # A field the rules name that no record has: a rule on it checks nothing. A note, not a
    # warning: a field that is there only now and then (a sale price) is no fault.
    if n:
        named = [name for name, frule in rules.fields.items() if not frule.required]
        named += [*rules.key, *(b.unit_error.fields or [])]
        for name in dict.fromkeys(named):
            if name not in results:
                add(
                    "batch.field_absent",
                    Severity.INFO,
                    f"No record has the field {name} that the rules name: what the rules "
                    "say about it checked nothing. Is the name spelled as in the file?",
                    field=name,
                    observed=0,
                    expected={"records": n},
                )

    if not baseline.available:
        add(
            "batch.baseline",
            Severity.INFO,
            f"No baseline yet: {baseline.candidate_runs} of {baseline.min_runs} passing runs. "
            "History comparisons start once there are enough.",
            observed=baseline.candidate_runs,
            expected=baseline.min_runs,
        )
        return out
    if baseline.warn_runs:
        add(
            "batch.baseline",
            Severity.INFO,
            f"Fewer than {baseline.min_runs} runs passed, so this run is compared with the "
            f"last {len(baseline.run_ids)} runs that ended in pass or warn "
            f"({baseline.warn_runs} in warn).",
            observed=baseline.warn_runs,
            expected=baseline.min_runs,
        )

    # Row count against the baseline median.
    median = baseline.row_count_median or 0.0
    if median > 0:
        change = (n - median) / median * 100
        sev = None
        above = b.row_count.hold_above_pct
        if change < -b.row_count.hold_pct or (above is not None and change > above):
            sev = Severity.HOLD
        elif abs(change) > b.row_count.warn_pct:
            sev = Severity.WARN
        if sev is not None:
            direction = "below" if change < 0 else "above"
            add(
                "batch.row_count",
                sev,
                f"Row count {n} is {abs(change):,.0f}% {direction} baseline {median:g}.",
                observed=n,
                expected={
                    "baseline": median,
                    "warn_pct": b.row_count.warn_pct,
                    "hold_pct": b.row_count.hold_pct,
                    "hold_above_pct": above,
                },
            )

    fields = list(rules.fields) or sorted(baseline.fields)
    for name in fields:
        base = baseline.fields.get(name)
        if base is None:
            continue
        cur = results.get(name)
        cov_now = cur.coverage if cur is not None else 0.0
        if base.get("coverage") is not None and n:
            drop = (base["coverage"] - cov_now) * 100
            sev = None
            if drop > b.coverage.hold_drop_points:
                sev = Severity.HOLD
            elif drop > b.coverage.warn_drop_points:
                sev = Severity.WARN
            if sev is not None:
                add(
                    "batch.coverage",
                    sev,
                    f"Coverage of {name} fell from {_pct(base['coverage'] * 100)} to "
                    f"{_pct(cov_now * 100)} ({drop:.1f} points).",
                    field=name,
                    observed=round(cov_now * 100, 4),
                    expected={"baseline": round(base["coverage"] * 100, 4)},
                )
        # A field that was a number in earlier runs and is text now ("N/A", "call us").
        was_number = base.get("numeric_share")
        if cur is not None and was_number is not None and was_number >= 0.95:
            present = cur.count - cur.null_count
            share_now = cur.numeric_count / present if present else was_number
            drop = (was_number - share_now) * 100
            sev = None
            if drop > b.coverage.hold_drop_points:
                sev = Severity.HOLD
            elif drop > b.coverage.warn_drop_points:
                sev = Severity.WARN
            if sev is not None:
                add(
                    "batch.numeric_share",
                    sev,
                    f"Only {_pct(share_now * 100)} of the {name} values are numbers; in "
                    f"earlier runs {_pct(was_number * 100)} were.",
                    field=name,
                    observed=round(share_now * 100, 4),
                    expected={"baseline": round(was_number * 100, 4)},
                )
        # A field that held different values in earlier runs and holds one value now.
        had = base.get("distinct_count")
        if (
            cur is not None
            and had is not None
            and had >= b.constant.min_distinct
            and cur.distinct_count == 1
            and cur.count - cur.null_count >= b.constant.min_records
        ):
            only: Any = next(iter(batch.stats.strings(name)), None)
            if only is None:
                numbers_now = batch.stats.numbers(name)
                only = numbers_now[0] if numbers_now else None
            same = "the same" if hide else f"the same ({shown_value(only)!r})"
            add(
                "batch.constant",
                b.constant.severity,
                f"Every {name} value is {same}; earlier runs had {had:g} different values.",
                field=name,
                observed=1 if hide else shown_value(only),
                expected={"baseline_distinct": had, "min_distinct": b.constant.min_distinct},
            )
        numbers = batch.stats.numbers(name)
        hist = base.get("hist")
        if hist and numbers and not base.get("moving"):
            value = psi(bin_shares(numbers, hist["edges"]), hist["shares"])
            sev = None
            if b.distribution.psi_hold is not None and value > b.distribution.psi_hold:
                sev = Severity.HOLD
            elif value > b.distribution.psi_warn:
                sev = Severity.WARN
            if sev is not None:
                add(
                    "batch.distribution.numeric",
                    sev,
                    f"The distribution of {name} shifted (PSI {value:.2f}, limit "
                    f"{b.distribution.psi_warn:g}).",
                    field=name,
                    observed=round(value, 6),
                    expected={"psi_warn": b.distribution.psi_warn},
                )
        strings = batch.stats.strings(name)
        known = base.get("top_values") or []
        distinct = base.get("distinct_count")
        if (
            strings
            and known
            and distinct is not None
            and distinct <= TOP_VALUES
            and not base.get("new_every_run")  # a scrape date is new on every run
        ):
            total = sum(strings.values())
            seen = set(known)
            # Runs under ``keep_values: 0`` stored a hash in place of each value.
            hashed = any(isinstance(v, str) and v.startswith(VALUE_MARK) for v in known)
            unseen = sorted(
                v for v in strings if v not in seen and not (hashed and value_mark(v) in seen)
            )
            new = sum(strings[v] for v in unseen)
            share = new / total * 100
            if share > b.distribution.new_values_warn_pct:
                such = "" if hide else f" (e.g. {', '.join(map(repr, unseen[:5]))})"
                add(
                    "batch.distribution.categorical",
                    Severity.WARN,
                    f"{_pct(share)} of {name} values were never seen before{such}.",
                    field=name,
                    observed=len(unseen) if hide else unseen[:5],
                    expected={"new_values_warn_pct": b.distribution.new_values_warn_pct},
                )

    # Unit errors: median moved by about x100 or x1000 (either way).
    checked = b.unit_error.fields
    if checked is None:  # not said: the fields that hold money (see unit_fields)
        checked = unit_fields(rules)
    prev = baseline.previous_value_hashes
    keys_now = [k for k in batch.value_hashes if k != IGNORED_FIELDS_KEY]
    new_keys = sum(1 for k in keys_now if k not in prev)
    for name in checked:
        base = baseline.fields.get(name) or {}
        numbers = batch.stats.numbers(name)
        if not numbers or not base.get("p50") or base.get("moving"):
            continue
        median_now = statistics.median(numbers)
        ratio = median_now / base["p50"]
        tol = b.unit_error.tolerance_pct / 100
        told = False
        for r in b.unit_error.ratios:
            for factor, word in ((r, "times"), (1 / r, "1/")):
                if ratio > 0 and abs(ratio / factor - 1) <= tol:
                    told = True
                    shown = f"about {r:g}x" if word == "times" else f"about 1/{r:g} of"
                    add(
                        "batch.unit_error",
                        b.unit_error.severity,
                        f"Median {name} {_num(median_now)} is {shown} the baseline "
                        f"{_num(base['p50'])}: a unit or scale error?",
                        field=name,
                        observed=median_now,
                        expected={"baseline_p50": base["p50"], "ratio": factor},
                    )
        # The median moved by a factor no price moves by between two runs, whatever the
        # number: times 10 (a lost decimal point), times 60 or 1/80 (another currency).
        shift = b.unit_error.shift_factor
        if not told and shift is not None and ratio > 0 and not 1 / shift < ratio < shift:
            times = f"{ratio:,.1f}x" if ratio >= 1 else f"1/{1 / ratio:,.1f} of"
            add(
                "batch.unit_error",
                b.unit_error.severity,
                f"Median {name} {_num(median_now)} is {times} the baseline "
                f"{_num(base['p50'])}, more than {shift:g}x away: another unit, scale or "
                "currency?",
                field=name,
                observed=median_now,
                expected={"baseline_p50": base["p50"], "shift_factor": shift},
            )
            told = True
        # Single values far outside what the baseline held: the median does not move when
        # one price in ten is times 100.
        far = b.unit_error.outlier_factor
        high, low = base.get("p95"), base.get("p05")
        if not told and far is not None and high is not None and high > 0:
            floor = low / far if low is not None and low > 0 else None
            out_now = sum(1 for v in numbers if v > high * far or (floor and 0 < v < floor))
            share = out_now / len(numbers) * 100
            # A new product line has prices of its own, and is no unit error. With a key in
            # the rules, the far values that records new in this run can account for do not
            # count for a hold: what is left is at least that many records the previous run
            # had, with a value far outside every earlier run. (Without a key a changed row
            # is a new row, and every far value counts.)
            in_new = min(new_keys, out_now) if rules.key and prev else 0
            known_share = (out_now - in_new) / len(numbers) * 100
            sev = None
            hold_at = b.unit_error.outlier_hold_pct
            if hold_at is not None and known_share > hold_at:
                sev = b.unit_error.severity
            elif share > b.unit_error.outlier_warn_pct:
                sev = Severity.WARN
            if sev is not None:
                new_part = (
                    f" Up to {in_new:,} of them are in records the previous run did not have: "
                    "a new line of products has prices of its own."
                    if in_new
                    else ""
                )
                add(
                    "batch.unit_error",
                    sev,
                    f"{_pct(share)} of the {name} values ({out_now:,} of {len(numbers):,}) lie "
                    f"more than {far:g}x outside what earlier runs held (5th to 95th "
                    f"percentile {_num(low or 0.0)} to {_num(high)}): part of the values in "
                    f"another unit or scale?{new_part}",
                    field=name,
                    observed=round(share, 4),
                    expected={"baseline_p05": low, "baseline_p95": high, "outlier_factor": far},
                )

    # Changed share: same dedupe key, different values, vs the previous passing run. Records
    # from pages the conditional cache found unchanged are left out: they cannot have changed.
    # Keys: how many of this run's records the previous run did not have at all. Records
    # that are all new compare with nothing below, so a file whose every row comes from
    # another site passed. Not judged for a feed whose keys are new on every run. Rules
    # without a key compare whole rows: a row counts as known when every field is the same,
    # and the check runs when the previous run shared half of its rows or more with the
    # run before it (a feed whose rows change on every run has nothing to compare).
    keys_then = len(prev) - (IGNORED_FIELDS_KEY in prev)
    rule_keys = b.changed_share
    if rules.key:
        recurring = not any((baseline.fields.get(f) or {}).get("new_every_run") for f in rules.key)
    else:
        shared = baseline.previous_shared_pct
        # (rows hashed without other fields than last time are other rows, all of them)
        same_fields = prev.get(IGNORED_FIELDS_KEY, "") == batch.value_hashes.get(
            IGNORED_FIELDS_KEY, ""
        )
        recurring = shared is not None and shared >= KEYLESS_SHARED_PCT and same_fields
    if recurring and len(keys_now) >= MIN_KEYS and keys_then >= MIN_KEYS:
        share = new_keys / len(keys_now) * 100
        sev = None
        if rule_keys.new_keys_hold_pct is not None and share > rule_keys.new_keys_hold_pct:
            sev = Severity.HOLD
        elif rule_keys.new_keys_warn_pct is not None and share > rule_keys.new_keys_warn_pct:
            sev = Severity.WARN
        if sev is not None:
            what = (
                f"have a key ({', '.join(rules.key)}) that the previous run did not have: are "
                "these the records of another site, section or key format?"
                if rules.key
                else "are not in the previous run as they are, and "
                f"{_pct(baseline.previous_shared_pct or 0.0)} of that run's records were in the "
                "run before it: are these the records of another site or section, or did "
                "every row change? (The rules name no `key`, so a row counts as known only "
                "when every field is the same.)"
            )
            add(
                "batch.new_keys",
                sev,
                f"{_pct(share)} of the records ({new_keys:,} of {len(keys_now):,}) {what}",
                observed=round(share, 4),
                expected={
                    "new_keys_warn_pct": rule_keys.new_keys_warn_pct,
                    "new_keys_hold_pct": rule_keys.new_keys_hold_pct,
                },
            )
    # (rules without a key: a row is its own key, so no row is "the same record, changed")
    common = [
        k
        for k in batch.value_hashes
        if rules.key and k in prev and k not in batch.unchanged_keys and k != IGNORED_FIELDS_KEY
    ]
    ignored_then = prev.get(IGNORED_FIELDS_KEY, "")
    ignored_now = batch.value_hashes.get(IGNORED_FIELDS_KEY, "")
    if common and ignored_then != ignored_now:
        add(
            "batch.changed_share",
            Severity.INFO,
            "The fields under batch.changed_share.ignore changed since the previous run, so "
            "the share of changed records is not compared this time.",
            observed=ignored_now.split(",") if ignored_now else [],
            expected=ignored_then.split(",") if ignored_then else [],
        )
    elif common:
        changed = sum(1 for k in common if batch.value_hashes[k] != prev[k])
        share = changed / len(common) * 100
        rule = b.changed_share
        sev = None
        if rule.hold_above_pct is not None and share > rule.hold_above_pct:
            sev = Severity.HOLD
        elif share > rule.warn_above_pct or (
            rule.warn_below_pct is not None and share < rule.warn_below_pct
        ):
            sev = Severity.WARN
        if sev is not None:
            hint = ""
            fresh = sorted(
                name
                for name, base in baseline.fields.items()
                if (base.get("new_every_run") or base.get("moving"))
                and name not in batch.hash_ignore
            )
            if fresh and share > rule.warn_above_pct:
                hint = (
                    f" {', '.join(fresh)} had new values on every earlier run: if that is a "
                    "scrape time, name it under batch.changed_share.ignore."
                )
            add(
                "batch.changed_share",
                sev,
                f"{_pct(share)} of {len(common)} records seen in the previous run changed." + hint,
                observed=round(share, 4),
                expected=rule.model_dump(),
            )
    return out
