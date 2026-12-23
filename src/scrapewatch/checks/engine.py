"""Per-record and per-batch checks."""

from __future__ import annotations

import functools
import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

from scrapewatch._version import __version__
from scrapewatch.checks.batch import IGNORED_FIELDS_KEY, MIN_KEYS, BatchStats, batch_findings
from scrapewatch.checks.expr import compile_expr, evaluate
from scrapewatch.checks.rules import DataRules, FieldRule, load_data_rules
from scrapewatch.checks.verdict import compute_verdict
from scrapewatch.clean import dedupe_key
from scrapewatch.clean.pipeline import run_normalizers
from scrapewatch.config import config_hash, load_settings
from scrapewatch.errors import ReadError
from scrapewatch.history.baselines import Baseline, compute_baseline
from scrapewatch.history.store import HistoryStore, open_store
from scrapewatch.io.readers import read_records
from scrapewatch.models import Finding, FindingScope, Fix, Record, Run, RunStatus, Severity

PRUNE_EVERY_RUNS = 20  # same cadence as Watch.finish (architecture 12.4)


class CheckResult(BaseModel):
    """Everything ``check_records`` produces."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)
    records: list[Record] = Field(default_factory=list)
    batch_findings: list[Finding] = Field(default_factory=list)
    run: Run


class RecordChecker:
    """Compiled form of a DataRules object for fast per-record checks.

    Holds the JSON Schema validator, compiled regexes and expressions, and the dedupe keys
    seen so far in the run (so later duplicates are marked).
    """

    def __init__(self, rules: DataRules, *, today: date | None = None) -> None:
        """Compile everything once. ``today`` (UTC by default) is what date limits count from."""
        self.rules = rules
        self.today = today or datetime.now(UTC).date()
        self.required = frozenset(n for n, f in rules.fields.items() if f.required)
        self.seen_rows: set[int] = set()  # whole rows, when the rules name no key
        schema = rules.json_schema if isinstance(rules.json_schema, dict) else None
        self.validator = Draft202012Validator(schema) if schema is not None else None
        self.regexes = {
            name: re.compile(f.regex) for name, f in rules.fields.items() if f.regex is not None
        }
        self.cross = [
            (r, compile_expr(r.expr), compile_expr(r.when) if r.when else None) for r in rules.cross
        ]
        self.seen_keys: set[str] = set()

    def check(
        self, data: Mapping[str, Any], *, run_id: str, record_id: str | None = None
    ) -> Record:
        """Clean, then schema, field and cross rules, then the dedupe key."""
        record = Record(run_id=run_id, data=dict(data))
        if record_id is not None:
            record.record_id = record_id
        values = record.data
        findings: list[Finding] = []
        fixes: list[Fix] = []

        def finding(check: str, severity: Severity, message: str, **kw: Any) -> None:
            findings.append(
                Finding(
                    run_id=run_id,
                    scope=FindingScope.RECORD,
                    ref=record.record_id,
                    check=check,
                    severity=severity,
                    message=message,
                    **kw,
                )
            )

        # 1. cleaning
        for name, rule in self.rules.fields.items():
            if not rule.clean:
                continue
            present = name in values
            result = run_normalizers(
                name,
                values.get(name),
                rule.clean,
                rule.clean_options,
                run_id=run_id,
                record_id=record.record_id,
                severity=rule.severity,
                field_type=rule.type,
            )
            if present or result.fixes:
                values[name] = result.value
            fixes.extend(result.fixes)
            findings.extend(result.findings)
            for key, val in result.extra.items():
                current = values.get(key)
                if not _missing(current) and current != val:
                    finding(
                        f"clean.{result.extra_source[key]}.extra_conflict",
                        Severity.INFO,
                        f"{key} is {current!r} but {name} {result.fixes[0].before!r} says {val!r}"
                        if result.fixes
                        else f"{key} is {current!r} but {name} says {val!r}",
                        field=key,
                        observed=current,
                        expected=val,
                    )
                if _missing(current):
                    fixes.append(
                        Fix(
                            field=key,
                            normalizer=result.extra_source[key],
                            before=values.get(key),
                            after=val,
                        )
                    )
                    values[key] = val
        # 2. JSON Schema
        schema_failed = False
        if self.validator is not None:
            for err in sorted(self.validator.iter_errors(values), key=lambda e: list(e.path)):
                schema_failed = True
                pointer = "/" + "/".join(str(p) for p in err.absolute_path)
                finding(
                    "schema.invalid",
                    Severity.INFO,
                    f"{pointer}: {err.message}",
                    field=pointer,
                    observed=None if isinstance(err.instance, (dict, list)) else err.instance,
                    expected={str(err.validator): err.validator_value}
                    if not isinstance(err.validator_value, (dict, list))
                    else str(err.validator),
                )
        # 3. field rules
        for name, rule in self.rules.fields.items():
            for check, message, observed, expected in self._field_problems(name, rule, values):
                finding(
                    check,
                    rule.severity,
                    message,
                    field=name,
                    observed=observed,
                    expected=expected,
                )
        # 4. cross rules
        for crule, expr, when in self.cross:
            try:
                if when is not None and not evaluate(when, values):
                    continue
                ok = evaluate(expr, values)
            except Exception as exc:
                finding(
                    f"cross.{crule.id}",
                    Severity.INFO,
                    f"{crule.expr} could not be evaluated: {type(exc).__name__}: {exc}",
                    rule_id=crule.id,
                )
                continue
            if not ok:
                finding(
                    f"cross.{crule.id}",
                    crule.severity,
                    crule.message or f"{crule.expr} is false",
                    rule_id=crule.id,
                    expected=crule.expr,
                )
        # 5. dedupe key
        duplicate = False
        if self.rules.key:
            dkey = dedupe_key(values, self.rules.key)
            if dkey is None:
                missing = [k for k in self.rules.key if _missing(values.get(k))]
                finding(
                    "dup.key_missing",
                    Severity.WARN,
                    f"dedupe key field(s) missing: {', '.join(missing)}",
                    expected=self.rules.key,
                )
            else:
                record.dedupe_key = dkey
                if dkey in self.seen_keys:
                    duplicate = True
                    finding("dup.repeat", Severity.INFO, "duplicate of an earlier record")
                else:
                    self.seen_keys.add(dkey)
        else:
            # No key: a row that repeats an earlier row value for value is a duplicate.
            row = _row_hash(values)
            if row in self.seen_rows:
                duplicate = True
                finding("dup.repeat", Severity.INFO, "the same as an earlier record")
            else:
                self.seen_rows.add(row)
        record.findings = findings
        record.fixes = fixes
        # A record without a required field is not usable, whatever the field's severity:
        # it counts in neither the usable records nor the cost per usable record (W-17).
        # A required field whose value is not of its type ("N/A" for a price) is as good as
        # missing.
        record.usable = not (
            schema_failed
            or duplicate
            or any(
                f.severity == Severity.HOLD
                or f.check == "field.required"
                or (f.check == "field.type" and f.field in self.required)
                for f in findings
            )
        )
        return record

    def _field_problems(
        self, name: str, rule: FieldRule, values: Mapping[str, Any]
    ) -> list[tuple[str, str, Any, Any]]:
        value = values.get(name)
        if _missing(value):
            if rule.required:
                return [("field.required", f"{name} is missing", value, "a value")]
            if value is None and name in values and not rule.nullable:
                return [("field.type", f"{name} is null", None, "not null")]
            return []
        if rule.type is not None and not _type_ok(rule.type, value):
            shown = _short(value)
            return [("field.type", f"{name} {shown} is not of type {rule.type}", value, rule.type)]
        out: list[tuple[str, str, Any, Any]] = []
        if rule.max_days_ahead is not None or rule.max_age_days is not None:
            day = _day_of(value)
            if day is not None:
                ahead = (day - self.today).days
                if rule.max_days_ahead is not None and ahead > rule.max_days_ahead:
                    out.append(
                        (
                            "field.date",
                            f"{name} {_short(value)} is {ahead:,} day(s) after today",
                            value,
                            {"max_days_ahead": rule.max_days_ahead},
                        )
                    )
                if rule.max_age_days is not None and -ahead > rule.max_age_days:
                    out.append(
                        (
                            "field.date",
                            f"{name} {_short(value)} is {-ahead:,} day(s) old",
                            value,
                            {"max_age_days": rule.max_age_days},
                        )
                    )
        if _is_number(value):
            number = _as_float(value)
            if rule.min is not None and number < rule.min:
                out.append(
                    (
                        "field.range",
                        f"{name} {value} is below min {rule.min:g}",
                        value,
                        {"min": rule.min},
                    )
                )
            if rule.max is not None and number > rule.max:
                out.append(
                    (
                        "field.range",
                        f"{name} {value} is above max {rule.max:g}",
                        value,
                        {"max": rule.max},
                    )
                )
        if isinstance(value, (str, list)):
            n = len(value)
            if rule.min_length is not None and n < rule.min_length:
                out.append(
                    (
                        "field.length",
                        f"{name} has length {n}, below {rule.min_length}",
                        n,
                        {"min_length": rule.min_length},
                    )
                )
            if rule.max_length is not None and n > rule.max_length:
                out.append(
                    (
                        "field.length",
                        f"{name} has length {n}, above {rule.max_length}",
                        n,
                        {"max_length": rule.max_length},
                    )
                )
        if name in self.regexes and isinstance(value, str) and not self.regexes[name].search(value):
            out.append(
                (
                    "field.regex",
                    f"{name} {_short(value)} does not match {rule.regex}",
                    value,
                    rule.regex,
                )
            )
        if rule.allowed is not None and value not in rule.allowed:
            out.append(
                (
                    "field.allowed",
                    f"{name} {_short(value)} is not one of {rule.allowed}",
                    value,
                    rule.allowed,
                )
            )
        return out


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _is_number(value: Any) -> bool:
    """An int, a float or a Decimal that is a number one can compare.

    NaN and infinity are not: ``NaN < 0`` and ``NaN > 1000`` are both false, so a column of
    NaN (what a data frame writes where no price was parsed) passed ``min`` and ``max`` and
    was published. A Decimal is what Parquet gives for a decimal column.
    """
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, Decimal) and value.is_finite()


def _as_float(value: Any) -> float:
    """``float(value)``; an int too large for a float is infinite on its own side."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def _short(value: Any, limit: int = 60) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _row_hash(values: Mapping[str, Any]) -> int:
    """A number that is the same for two rows with the same names and values."""
    try:
        return hash(frozenset(values.items()))
    except TypeError:  # a list or an object among the values
        return hash(json.dumps(values, sort_keys=True, separators=(",", ":"), default=str))


def _day_of(value: Any) -> date | None:
    """The calendar day (UTC for a time with a zone) of a date or datetime value."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, str):
        try:
            if _DATE_RE.match(value):
                return date.fromisoformat(value)
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return (moment.astimezone(UTC) if moment.tzinfo is not None else moment).date()


def _type_ok(kind: str, value: Any) -> bool:
    if kind == "string":
        return isinstance(value, str)
    if kind == "number":
        return _is_number(value)
    if kind == "integer":
        return _is_number(value) and _as_float(value).is_integer()
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "url":
        if not isinstance(value, str):
            return False
        try:
            parts = urlsplit(value)
        except ValueError:
            return False
        return parts.scheme in ("http", "https") and bool(parts.netloc)
    if kind == "date":
        if isinstance(value, date) and not isinstance(value, datetime):
            return True
        if not isinstance(value, str) or not _DATE_RE.match(value):
            return False
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
        return True
    if kind == "datetime":
        if isinstance(value, datetime):
            return True
        if not isinstance(value, str) or ("T" not in value and " " not in value):
            return False
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return False
        return True
    return True  # pragma: no cover - FieldType is a closed Literal


def check_record(
    data: Mapping[str, Any],
    rules: DataRules | RecordChecker,
    *,
    run_id: str,
) -> Record:
    """Apply cleaning, then schema, field and cross rules to one item.

    Pass a :class:`RecordChecker` (built once per run) to get duplicate detection across
    records and to avoid recompiling the rules for every item.
    """
    checker = rules if isinstance(rules, RecordChecker) else RecordChecker(rules)
    return checker.check(data, run_id=run_id)


def check_batch(
    records: list[Record], rules: DataRules, baseline: Baseline, *, run_id: str
) -> list[Finding]:
    """Duplicates and batch-vs-history rules."""
    return batch_findings(BatchStats.from_records(records, rules), rules, baseline, run_id=run_id)


def check_records(
    items: Iterable[Mapping[str, Any]],
    rules: DataRules,
    *,
    baseline: Baseline | None = None,
    run: Run | None = None,
    keep_records: bool = True,
    failure: str | None = None,
    batch: BatchStats | None = None,
    notes: Iterable[Finding] = (),
    late: Callable[[BatchStats], Iterable[Finding]] | None = None,
) -> CheckResult:
    """Check an iterable of items end to end (records, batch findings, verdict).

    The verdict fails closed: if anything raises while checking, the run is held with the
    reason, and the records checked so far are returned. ``keep_records=False`` streams: the
    result holds no records, only the run with its counts and evidence. ``failure`` is the
    reason of an earlier failure (history unreadable): the run is held with it. A
    :class:`ReadError` from the items (an unreadable input file) is raised, not held. Pass
    ``batch`` to keep the accumulated statistics (field stats, value hashes) for storing.
    ``notes`` are findings about the run that the caller made before the rows were read;
    they count in the verdict like the batch findings. ``late`` is called once the rows are
    read and returns more of them (a comparison that needs the history store).
    """
    run = run or Run(name=rules.name)
    baseline = baseline or Baseline()
    checker = RecordChecker(rules)
    batch = batch if batch is not None else BatchStats(rules)
    records: list[Record] = []
    findings: list[Finding] = []
    reasons = [failure] if failure else []
    try:
        for item in items:
            rec = checker.check(item, run_id=run.run_id)
            if keep_records:
                records.append(rec)
            batch.add(rec)
        findings = [*notes, *batch_findings(batch, rules, baseline, run_id=run.run_id)]
        if late is not None:
            findings += late(batch)
    except ReadError:
        raise
    except Exception as exc:
        reasons.append(f"{type(exc).__name__}: {exc}")
    for reason in reasons:
        findings.append(
            Finding(
                run_id=run.run_id,
                scope=FindingScope.RUN,
                check="run.checks_failed",
                severity=Severity.HOLD,
                message=f"The checks failed: {reason}",
            )
        )
    fill_record_counts(run, batch)
    run.findings = [*run.findings, *findings]
    run.verdict = compute_verdict(run, findings, rules.verdict, checks_failed=bool(reasons))
    run.verdict.baseline_runs = list(baseline.run_ids)
    return CheckResult(records=records, batch_findings=findings, run=run)


def fill_record_counts(run: Run, batch: BatchStats) -> None:
    """Record counters and evidence on the Run from a batch."""
    c = run.counts
    evidence = batch.evidence.result()
    run.evidence = evidence
    c.records = batch.records
    c.usable_records = batch.usable
    c.duplicates = batch.duplicates
    c.schema_invalid = batch.schema_invalid
    c.rule_breaking_records = batch.rule_breaking
    c.findings_by_severity = {}
    c.fixes_by_normalizer = {}
    c.flags = 0
    for f in evidence.findings:
        sev = f.severity.value
        c.findings_by_severity[sev] = c.findings_by_severity.get(sev, 0) + f.count
        if f.check.startswith("clean.") and f.severity != Severity.INFO:
            c.flags += f.count
    for fx in sorted(batch.evidence.fixes.values(), key=lambda x: (x.normalizer, x.field)):
        c.fixes_by_normalizer[fx.normalizer] = (
            c.fixes_by_normalizer.get(fx.normalizer, 0) + fx.count
        )


OLD_COPY_PROBE = 50  # records looked up before a whole earlier run is read


def _old_copy(
    store: HistoryStore, baseline: Baseline, run: Run, batch: BatchStats
) -> list[Finding]:
    """This file is, record for record, the file of an earlier run and not of the last one.

    A cache or a mirror that serves the copy of four days ago gives a file with every row in
    place and every rule kept. Against the run before it, it is a file with some changes;
    against the run it is a copy of, it is the same file. A file equal to the last run's is
    a site that did not change, and is not meant here.
    """
    now = batch.value_hashes
    keys = [k for k in now if k != IGNORED_FIELDS_KEY]
    least = batch.rules.batch.old_copy_min_pct if batch.rules is not None else None
    if least is None or len(keys) < MIN_KEYS or now == baseline.previous_value_hashes:
        return []
    # An old copy differs from the last run by all that changed in between. One price that
    # went up for a day and came back also gives a file equal to the one before last.
    prev = baseline.previous_value_hashes
    differ = sum(1 for k in keys if prev.get(k) != now[k]) + sum(1 for k in prev if k not in now)
    if differ / len(keys) * 100 <= least:
        return []
    probe = keys[:OLD_COPY_PROBE]
    for age, run_id in enumerate(baseline.run_ids[1:], start=2):
        if store.value_hash_count(run_id) != len(now):
            continue
        if store.value_hashes_of(run_id, probe) != {k: now[k] for k in probe}:
            continue
        if store.value_hashes(run_id) != now:
            continue
        return [
            Finding(
                run_id=run.run_id,
                scope=FindingScope.BATCH,
                check="batch.old_copy",
                severity=Severity.WARN,
                message=(
                    f"Every one of the {len(keys):,} records is the same as in run "
                    f"{run_id[:8]} ({age} runs ago), and the run before this one was "
                    "different: is this an old copy (a cache, a mirror, a file that was "
                    "not written anew), or did every change since go back?"
                ),
                observed=run_id,
                expected={"runs_ago": age},
            )
        ]
    return []


def _history_elsewhere(run: Run, published: str, history: Path, runs: int) -> Finding:
    """A published file is about to be replaced by one that was not compared with it.

    The gate promoted a run before, and this history does not know that run: the runs the
    live file came from are somewhere else (the default folder is relative to where the
    command starts, so a job started from another folder has none of them), or they are
    gone. Without them a file with three quarters of its rows missing passes: against no
    baseline at all, or (``runs`` above 0) against the runs of a history that belongs to
    another folder, where the feed was a quarter of its size.
    """
    compared = (
        f"has no baseline for {run.name!r}: this file would replace a published file "
        "without being compared with any earlier run"
        if not runs
        else f"compares this file with {runs} other run(s) of {run.name!r}: this file would "
        "replace a published file without being compared with the runs it came from"
    )
    return Finding(
        run_id=run.run_id,
        scope=FindingScope.RUN,
        check="batch.history_elsewhere",
        severity=Severity.HOLD,
        message=(
            f"The file that is live came from run {published[:8]}, and the history at "
            f"{history.resolve()} does not know that run and {compared}. "
            "The default history folder is relative to the folder the "
            "command starts in: pass --history DIR, or set SCRAPEWATCH_HISTORY__PATH. To "
            "start a new history on purpose, remove last-good.json from the .scrapewatch "
            "folder beside the live file."
        ),
    )


def check(
    path: str | Path,
    *,
    rules: str | Path | DataRules,
    history: str | Path | None = None,
    name: str | None = None,
    fmt: str | None = None,
    published_run: str | None = None,
) -> Run:
    """Check a CSV, JSONL or Parquet file. This is what ``scrapewatch check`` calls.

    Rows are streamed: cleaned and checked one at a time, compared with the history of runs
    of the same name (``history`` directory, default ``history.path`` from the environment or
    ``.scrapewatch``), and stored there. Raises :class:`RulesError` for bad rules and
    :class:`ReadError` for an unreadable file; history problems hold the run (fail closed).
    ``published_run`` is the id of the run the publish gate promoted last: when the history
    does not know that run, the file is being compared with other runs than the published
    one (or with none), and the run is held (``batch.history_elsewhere``).
    """
    data_rules = rules if isinstance(rules, DataRules) else load_data_rules(rules)
    settings = load_settings()
    if history is not None:
        settings.history.path = Path(history)
    source = Path(path)
    run = Run(
        name=name or (data_rules.name if data_rules.name != "default" else source.stem),
        integration="cli",
        scrapewatch_version=__version__,
        config_hash=config_hash(settings),
    )
    rows = read_records(source, fmt)  # format and path errors surface before any history work
    store: HistoryStore | None = None
    baseline = Baseline()
    failure: str | None = None
    notes: list[Finding] = []
    try:
        store = open_store(settings.history.path)
        baseline = compute_baseline(
            store, run.name, n=settings.history.baseline_runs, shared=not data_rules.key
        )
        if published_run is not None and store.get_run(published_run) is None:
            notes.append(
                _history_elsewhere(run, published_run, settings.history.path, len(baseline.run_ids))
            )
        store.start_run(run)
    except Exception as exc:  # fail closed: the run cannot be compared, so it is held
        failure = f"history at {settings.history.path} is not usable ({exc})"
        if store is not None:
            store.close()
            store = None
    batch = BatchStats(data_rules)
    try:
        check_records(
            rows,
            data_rules,
            baseline=baseline,
            run=run,
            keep_records=False,
            failure=failure,
            batch=batch,
            notes=notes,
            late=functools.partial(_old_copy, store, baseline, run) if store else None,
        )
        run.status = RunStatus.FINISHED
        run.finished_at = datetime.now(UTC)
        if store is not None:
            hidden = batch.evidence.keep_values == 0
            store.write_field_stats(run.run_id, batch.stats.result(hide_values=hidden))
            store.write_value_hashes(run.run_id, batch.value_hashes)
            store.write_findings(run.findings)
            store.finish_run(run)
            h = settings.history
            if store.run_count() % PRUNE_EVERY_RUNS == 0:
                store.prune(keep_runs=h.keep_runs, keep_event_days=h.keep_event_days)
        return run
    finally:
        if store is not None:
            store.close()
