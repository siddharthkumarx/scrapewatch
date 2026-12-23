"""The run lifecycle: ``watch()`` and the ``Watch`` object every integration talks to.

This module is the only place that wires history, cost, guard, checks, cleaning, report and
alerts together. Integrations call ``Watch.record_response`` / ``Watch.record_record`` and
nothing else. Every public method on ``Watch`` fails open: it catches its own exceptions,
increments ``counts.monitor_errors`` and returns.
"""

from __future__ import annotations

import functools
import logging
import statistics
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from scrapewatch._version import __version__
from scrapewatch.alerts.base import send_alerts
from scrapewatch.checks.batch import BatchStats, batch_findings, breaks_a_rule
from scrapewatch.checks.engine import RecordChecker
from scrapewatch.checks.rules import DataRules, VerdictThresholds, load_data_rules
from scrapewatch.checks.verdict import compute_verdict, not_finished
from scrapewatch.config import Settings, config_hash, load_settings
from scrapewatch.cost.meter import CostMeter
from scrapewatch.errors import AlertError
from scrapewatch.guard.classify import classify_body
from scrapewatch.guard.rules import GuardRuleSet, bundled_rules, load_rules
from scrapewatch.history.baselines import Baseline, compute_baseline
from scrapewatch.history.store import EventRow, HistoryStore, event_row, open_store, path_pattern
from scrapewatch.models import (
    BAD_LABELS,
    BytesSource,
    CacheInfo,
    ErrorInfo,
    Finding,
    FindingScope,
    GuardLabel,
    GuardResult,
    Record,
    ResourceType,
    ResponseEvent,
    Run,
    RunStatus,
    Severity,
    Verdict,
    VerdictStatus,
)
from scrapewatch.redact import cookie_names, redact_headers, redact_url
from scrapewatch.report.html import render_html, report_paths, write_html
from scrapewatch.report.summary import write_summary

logger = logging.getLogger("scrapewatch")

FLUSH_EVERY_EVENTS = 200
FLUSH_EVERY_SECONDS = 2.0
PRUNE_EVERY_RUNS = 20
BAD_EVENTS_KEPT = 20  # blocked or empty responses listed in the report
EMPTY_BODY_RULE = "generic.empty.no_body"  # judged for pages only (see _guard_hook)
SIZE_BASELINE_CACHE = 512  # (domain, path pattern) lookups kept per run
RETRY_KEYS_MAX = 50_000  # request keys remembered for retry linkage
_OVERHEAD_SAMPLES = 10_000
_LOG_INTERVAL_SECONDS = 60.0

T = TypeVar("T")


@dataclass
class ResponseContext:
    """In-memory view of one response while hooks run. Never stored."""

    body: bytes | str | None
    raw_url: str
    raw_final_url: str | None
    raw_headers: Mapping[str, str]
    meta: Mapping[str, Any] = field(default_factory=dict)


ResponseHook = Callable[["Watch", ResponseEvent, ResponseContext], None]
RecordHook = Callable[["Watch", Record], None]


class _RateLimitedLog:
    """Log a monitor failure once per (where, exception type) per minute."""

    def __init__(self) -> None:
        self._last: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def warn(self, where: str, exc: BaseException) -> None:
        key = (where, type(exc).__name__)
        now = time.monotonic()
        with self._lock:
            last = self._last.get(key)
            if last is not None and now - last < _LOG_INTERVAL_SECONDS:
                return
            self._last[key] = now
        logger.warning(
            "scrapewatch monitoring error in %s: %s: %s (counted, scraper unaffected)",
            where,
            type(exc).__name__,
            exc,
        )


def _guarded(where: str) -> Callable[[Callable[..., T]], Callable[..., T | None]]:
    """Wrap a ``Watch`` method so it fails open.

    Any ``Exception`` is counted in ``counts.monitor_errors``, logged (rate limited) and
    swallowed; the method returns None.
    """

    def deco(fn: Callable[..., T]) -> Callable[..., T | None]:
        @functools.wraps(fn)
        def wrapper(self: Watch, *args: Any, **kwargs: Any) -> T | None:
            try:
                return fn(self, *args, **kwargs)
            except Exception as exc:
                self._monitor_error(where, exc)
                return None

        return wrapper

    return deco


def _domain(url: str) -> str:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    return (host or "").lower() or "unknown"


class Watch:
    """A live run. Create it through :func:`watch`."""

    def __init__(
        self,
        settings: Settings,
        *,
        integration: str = "manual",
        rules: DataRules | None = None,
    ) -> None:
        """Initialise a run without starting it (``start()`` opens history and the clock).

        ``rules`` is a programmatic DataRules object; otherwise ``settings.rules`` is loaded.
        """
        self.settings = settings
        self.data_rules: DataRules | None = rules
        self.checker: RecordChecker | None = None
        self.checks_failed = False  # rules could not be loaded or a check crashed
        self.run = Run(
            name=settings.name,
            integration=integration,
            scrapewatch_version=__version__,
            config_hash=config_hash(settings),
        )
        # Until finish() the verdict is a hold that says so. It was a "pass" with no reasons,
        # and a gate asked inside the with-block published a run that was then held.
        self.run.verdict = not_finished()
        self._lock = threading.RLock()
        self._log = _RateLimitedLog()
        self._started = False
        self._finished = False
        self._queue: list[EventRow] = []  # stored form: far smaller than live events
        self._last_flush = time.monotonic()
        self._overhead_ms: deque[float] = deque(maxlen=_OVERHEAD_SAMPLES)
        self._response_hooks: list[tuple[str, ResponseHook]] = []
        self._record_hooks: list[tuple[str, RecordHook]] = []
        self.flushed_events = 0
        self.bad_events: list[ResponseEvent] = []  # first BAD_EVENTS_KEPT, for the report
        self.store: HistoryStore | None = None
        self.history_failed = False  # history could not be opened or written
        self.attached = False  # a worker writing events into a parent's run
        self._batch = BatchStats(rules)
        self.meter = CostMeter(settings.cost)
        self.guard_rules: GuardRuleSet | None = None
        self._finding_queue: list[Finding] = []
        self._size_cache: OrderedDict[tuple[str, str], int | None] = OrderedDict()
        self._attempts: OrderedDict[str, tuple[str, int]] = OrderedDict()
        self._response_hooks.append(("guard", _guard_hook))
        self._response_hooks.append(("cost", _cost_hook))
        self._record_hooks.append(("checks", _checks_hook))

    # --- lifecycle ----------------------------------------------------------------------
    def start(self) -> None:
        """Open the history store, load rules and baselines, mark the run running."""
        with self._lock:
            if self._started:
                return
            self._started = True
            self.run.started_at = datetime.now(tz=UTC)
            self.run.status = RunStatus.RUNNING
        self._step("load guard rules", self._load_guard_rules)
        self._step("load data rules", self._load_data_rules)
        if self._step("open history", self._open_store) and self.store is not None:
            self._step("start run", lambda: self._store_call("start_run", self.run))

    @classmethod
    def attach(
        cls,
        run_id: str,
        settings: Settings | None = None,
        *,
        config: str | Path | None = None,
        integration: str = "manual",
    ) -> Watch:
        """Join a run another process started (parallel workers, architecture 12.5).

        The worker writes its events into the parent's run and never updates the run row;
        the parent's ``finish()`` aggregates every writer's events from the store. Records
        should be recorded in the parent (field statistics are per run, not per writer).
        """
        w = cls(settings or load_settings(config), integration=integration)
        w.run.run_id = run_id
        w.attached = True
        with w._lock:
            w._started = True
        w._step("load guard rules", w._load_guard_rules)
        w._step("open history", w._open_store)
        return w

    def _load_guard_rules(self) -> None:
        g = self.settings.guard
        if not g.enabled:
            return
        if g.rules_path is None and not g.extra_rules:
            self.guard_rules = bundled_rules()
        else:
            self.guard_rules = load_rules(g.rules_path, extra=list(g.extra_rules))
        self.run.rules_version = self.guard_rules.rules_version

    def _load_data_rules(self) -> None:
        try:
            if self.data_rules is None and self.settings.rules is not None:
                self.data_rules = load_data_rules(self.settings.rules)
            if self.data_rules is not None:
                self.checker = RecordChecker(self.data_rules)
                self._batch.rules = self.data_rules
                self._batch.evidence.keep_values = self.data_rules.keep_values
        except Exception:
            self.checks_failed = True
            raise

    def _open_store(self) -> None:
        try:
            self.store = open_store(self.settings.history.path)
        except Exception:
            self.history_failed = True
            raise

    def _store_call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Call a store method; a failure marks history as failed and is re-raised."""
        if self.store is None:
            return None
        try:
            return getattr(self.store, method)(*args, **kwargs)
        except Exception:
            self.history_failed = True
            raise

    # --- responses ----------------------------------------------------------------------
    def record_response(
        self,
        url: str,
        *,
        status: int | None,
        headers: Mapping[str, str] | None = None,
        body: bytes | str | None = None,
        wire_bytes: int | None = None,
        body_bytes: int | None = None,
        bytes_source: str = "unknown",
        final_url: str | None = None,
        method: str = "GET",
        elapsed_ms: float | None = None,
        resource_type: str = "document",
        proxy: str | None = None,
        attempt: int = 1,
        retry_of: str | None = None,
        error: BaseException | None = None,
        meta: Mapping[str, Any] | None = None,
    ) -> ResponseEvent | None:
        """Build, classify, cost and store one response event.

        ``body`` is only inspected (first ``guard.body_window_bytes``), never stored.
        Returns the event, or None when monitoring failed (the failure is counted).
        """
        return self._record_response(
            url,
            status=status,
            headers=headers,
            body=body,
            wire_bytes=wire_bytes,
            body_bytes=body_bytes,
            bytes_source=bytes_source,
            final_url=final_url,
            method=method,
            elapsed_ms=elapsed_ms,
            resource_type=resource_type,
            proxy=proxy,
            attempt=attempt,
            retry_of=retry_of,
            error=error,
            meta=meta,
        )

    @_guarded("record_response")
    def _record_response(
        self,
        url: str,
        *,
        status: int | None,
        headers: Mapping[str, str] | None,
        body: bytes | str | None,
        wire_bytes: int | None,
        body_bytes: int | None,
        bytes_source: str,
        final_url: str | None,
        method: str,
        elapsed_ms: float | None,
        resource_type: str,
        proxy: str | None,
        attempt: int,
        retry_of: str | None,
        error: BaseException | None,
        meta: Mapping[str, Any] | None,
    ) -> ResponseEvent:
        t0 = time.perf_counter()
        raw_headers: Mapping[str, str] = headers if headers is not None else {}
        meta = meta or {}
        attempt, retry_of, request_key = self._link_retry(meta, attempt, retry_of)
        if body_bytes is None:
            body_bytes = _body_len(body)
        stored_final = redact_url(final_url) if final_url and final_url != url else None
        event = ResponseEvent(
            run_id=self.run.run_id,
            url=redact_url(url),
            final_url=stored_final,
            method=(method or "GET").upper(),
            domain=_domain(url),
            status=status,
            elapsed_ms=elapsed_ms,
            wire_bytes=max(0, int(wire_bytes or 0)),
            body_bytes=max(0, int(body_bytes or 0)),
            bytes_source=_bytes_source(bytes_source),
            resource_type=_resource_type(resource_type),
            proxy=proxy if proxy is not None else self.settings.cost.default_proxy,
            attempt=max(1, int(attempt)),
            retry_of=retry_of,
            headers=redact_headers(raw_headers),
            cookie_names=cookie_names(raw_headers),
            error=_error_info(error),
            integration=self.run.integration,
        )
        if error is not None and status is None:
            event.guard = GuardResult(label=GuardLabel.ERROR, signals=["transport error"])
        cache = meta.get("cache")
        if isinstance(cache, Mapping):
            event.cache = CacheInfo(
                conditional=bool(cache.get("conditional")),
                unchanged=bool(cache.get("unchanged")),
                deduped=bool(cache.get("deduped")),
            )
        if request_key is not None:
            with self._lock:
                first = retry_of or event.event_id
                self._attempts[request_key] = (first, event.attempt)
                self._attempts.move_to_end(request_key)
                while len(self._attempts) > RETRY_KEYS_MAX:
                    self._attempts.popitem(last=False)
        ctx = ResponseContext(
            body=body,
            raw_url=url,
            raw_final_url=final_url,
            raw_headers=raw_headers,
            meta=meta,
        )
        for name, hook in self._response_hooks:
            try:
                hook(self, event, ctx)
            except Exception as exc:
                self._monitor_error(f"response hook {name}", exc)
                event.monitor_error = _describe(name, exc)
                if name == "guard":
                    # A response the guard could not read is not known to be fine: it is
                    # never left with the default label ok (fail closed, W-14).
                    event.guard = GuardResult(
                        label=GuardLabel.UNKNOWN, signals=[f"guard failed: {type(exc).__name__}"]
                    )
        with self._lock:
            self._count_response(event)
            storing = self.store is not None and self.settings.store_events
            self._queue.append(event_row(event) if storing else ())  # () is only counted
            finding = _guard_finding(event)
            if finding is not None:
                sev = finding.severity.value
                fc = self.run.counts.findings_by_severity
                fc[sev] = fc.get(sev, 0) + 1
                self._finding_queue.append(finding)
            due = len(self._queue) >= FLUSH_EVERY_EVENTS or (
                time.monotonic() - self._last_flush >= FLUSH_EVERY_SECONDS
            )
        if due:
            self.flush()
        self._overhead_ms.append((time.perf_counter() - t0) * 1000.0)
        return event

    def _link_retry(
        self, meta: Mapping[str, Any], attempt: int, retry_of: str | None
    ) -> tuple[int, str | None, str | None]:
        """Attempt number and first event id from integration meta.

        ``meta["retry_times"]`` (Scrapy's counter) gives the attempt directly;
        ``meta["request_key"]`` (a stable id of one logical request) links a repeated key to
        the first attempt's event.
        """
        retry_times = meta.get("retry_times")
        if isinstance(retry_times, int) and retry_times > 0:
            attempt = max(attempt, retry_times + 1)
        key = meta.get("request_key")
        if key is None:
            return attempt, retry_of, None
        key = str(key)
        with self._lock:
            seen = self._attempts.get(key)
        if seen is not None:
            attempt = max(attempt, seen[1] + 1)
            retry_of = retry_of or seen[0]
        return attempt, retry_of, key

    def size_baseline(self, domain: str, url: str) -> int | None:
        """p50 body size of past OK documents for this domain and path pattern (LRU cached)."""
        if self.store is None:
            return None
        key = (domain, path_pattern(url))
        with self._lock:
            if key in self._size_cache:
                self._size_cache.move_to_end(key)
                return self._size_cache[key]
        found = self._store_call("size_baseline", *key)
        value = int(found[0]) if found else None
        with self._lock:
            self._size_cache[key] = value
            while len(self._size_cache) > SIZE_BASELINE_CACHE:
                self._size_cache.popitem(last=False)
        return value

    def _count_response(self, event: ResponseEvent) -> None:
        c = self.run.counts
        c.responses += 1
        if event.resource_type == ResourceType.DOCUMENT:
            c.document_responses += 1
            if event.guard.label in BAD_LABELS:
                c.bad_documents += 1
        label = event.guard.label.value
        c.by_label[label] = c.by_label.get(label, 0) + 1
        status = "null" if event.status is None else str(event.status)
        c.by_status[status] = c.by_status.get(status, 0) + 1
        if event.attempt > 1:
            c.retries += 1
        c.wire_bytes += event.wire_bytes
        c.by_domain[event.domain] = c.by_domain.get(event.domain, 0) + 1
        source = event.bytes_source.value
        c.by_bytes_source[source] = c.by_bytes_source.get(source, 0) + 1
        if event.guard.label in BAD_LABELS and len(self.bad_events) < BAD_EVENTS_KEPT:
            self.bad_events.append(event)

    # --- records ------------------------------------------------------------------------
    def record_record(
        self,
        data: Mapping[str, Any],
        *,
        source_event_id: str | None = None,
        unchanged: bool = False,
    ) -> Record | None:
        """Clean and check one scraped item; returns the Record with fixes and findings.

        ``unchanged=True`` marks an item from a page the conditional cache found unchanged
        (``scrapewatch.waste.ConditionalCache``): it counts in the row count but not in the
        changed-share check.
        """
        return self._record_record(data, source_event_id=source_event_id, unchanged=unchanged)

    @_guarded("record_record")
    def _record_record(
        self, data: Mapping[str, Any], *, source_event_id: str | None, unchanged: bool
    ) -> Record:
        t0 = time.perf_counter()
        record = Record(
            run_id=self.run.run_id,
            source_event_id=source_event_id,
            data=dict(data),
            unchanged=bool(unchanged),
        )
        for name, hook in self._record_hooks:
            try:
                hook(self, record)
            except Exception as exc:
                self._monitor_error(f"record hook {name}", exc)
        with self._lock:
            self._count_record(record)
            self._batch.add(record)
        self._overhead_ms.append((time.perf_counter() - t0) * 1000.0)
        return record

    def _count_record(self, record: Record) -> None:
        c = self.run.counts
        c.records += 1
        if record.usable:
            c.usable_records += 1
        if record.unchanged:
            c.unchanged_records += 1
        for finding in record.findings:
            sev = finding.severity.value
            c.findings_by_severity[sev] = c.findings_by_severity.get(sev, 0) + 1
            if finding.check.startswith("clean.") and finding.severity != Severity.INFO:
                c.flags += 1
            elif finding.check == "dup.repeat":
                c.duplicates += 1
        if any(f.check == "schema.invalid" for f in record.findings):
            c.schema_invalid += 1
        if record.findings and breaks_a_rule(record):
            c.rule_breaking_records += 1
        for fix in record.fixes:
            c.fixes_by_normalizer[fix.normalizer] = c.fixes_by_normalizer.get(fix.normalizer, 0) + 1

    # --- flushing -----------------------------------------------------------------------
    def flush(self) -> int:
        """Write queued events in one batch; returns how many were flushed (0 on failure)."""
        with self._lock:
            batch, self._queue = self._queue, []
            findings, self._finding_queue = self._finding_queue, []
            self._last_flush = time.monotonic()
        if not batch:
            return 0
        try:
            written = self._write_events(batch)
            if findings and self.store is not None and self.settings.store_events:
                self._store_call("write_findings", findings)
        except Exception as exc:
            self._monitor_error("flush", exc)
            return 0
        self.flushed_events += written
        self.run.counts.events_stored = self.flushed_events
        return written

    def _write_events(self, batch: list[EventRow]) -> int:
        """Persist a batch. Without a history store (or with store_events off) only counted."""
        if self.store is None or not self.settings.store_events:
            return len(batch)
        written: int = self._store_call("write_events", batch)
        return written

    # --- finish -------------------------------------------------------------------------
    def finish(self, *, crashed: bool = False) -> Run:
        """Run batch checks, compute the verdict and cost, write report, store, alert."""
        with self._lock:
            if self._finished:
                return self.run
            self._finished = True
        self._step("flush", self.flush)
        if self.attached:
            self._step("close history", self._close_store)
            return self.run
        self._step("aggregate", self._finish_aggregate)
        self._step("cost", self._finish_cost)
        self.run.finished_at = datetime.now(tz=UTC)
        self.run.status = RunStatus.CRASHED if crashed else RunStatus.FINISHED
        self._step("verdict", lambda: self._finish_verdict(crashed=crashed))
        self._step("overhead", self._finish_overhead)
        self._step("report", self._finish_report)
        self._step("store", self._finish_store)
        self._step("alerts", self._finish_alerts)
        self._step("prune", self._finish_prune)
        self._step("close history", self._close_store)
        return self.run

    def _finish_aggregate(self) -> None:
        """Take response counters from the store when other processes wrote events too."""
        if self.store is None or not self.settings.store_events:
            return
        if self._store_call("event_count", self.run.run_id) > self.flushed_events:
            counts = self._store_call("response_counts", self.run.run_id)
            for key, value in counts.items():
                setattr(self.run.counts, key, value)
            meter = CostMeter(self.settings.cost)
            meter.merge_extras(self.meter)
            for event in self._store_call("events", self.run.run_id):
                meter.add(event)
            self.meter = meter

    def _finish_cost(self) -> None:
        c = self.run.counts
        self.run.cost = self.meter.breakdown(usable_records=c.usable_records, records=c.records)
        self.run.waste = self.meter.waste()
        self.run.findings.extend(self.meter.findings(self.run.run_id))

    def _finish_store(self) -> None:
        if self.store is None:
            return
        self._store_call(
            "write_field_stats",
            self.run.run_id,
            self._batch.stats.result(hide_values=self._batch.evidence.keep_values == 0),
        )
        self._store_call("write_value_hashes", self.run.run_id, self._batch.value_hashes)
        self._store_call("write_findings", self.run.findings)
        self._store_call("finish_run", self.run)
        if (
            self.run.status == RunStatus.FINISHED
            and self.run.verdict.status == VerdictStatus.PASS
            and self.settings.store_events
        ):
            self._store_call("update_size_baselines", self.run.run_id)

    def _finish_prune(self) -> None:
        if self.store is None:
            return
        runs = self._store_call("run_count")
        if runs and runs % PRUNE_EVERY_RUNS == 0:
            h = self.settings.history
            self._store_call("prune", keep_runs=h.keep_runs, keep_event_days=h.keep_event_days)

    def _close_store(self) -> None:
        if self.store is not None:
            self.store.close()

    def _finish_verdict(self, *, crashed: bool) -> None:
        """Batch checks against the baseline, then the verdict. Fails closed (hold)."""
        try:
            self.run.evidence = self._batch.evidence.result()
            rules = self.data_rules
            failed = self.checks_failed or (self.history_failed and rules is not None)
            baseline = Baseline()
            findings: list[Finding] = []
            if rules is not None:
                if self.store is not None:
                    n = self.settings.history.baseline_runs
                    try:
                        baseline = compute_baseline(
                            self.store, self.run.name, n=n, shared=not rules.key
                        )
                    except Exception:
                        self.history_failed = failed = True
                        raise
                findings = batch_findings(self._batch, rules, baseline, run_id=self.run.run_id)
            self.run.findings.extend(findings)
            thresholds = rules.verdict if rules is not None else VerdictThresholds()
            verdict = compute_verdict(
                self.run,
                self.run.findings,
                thresholds,
                checks_failed=failed,
                expect_records=rules is not None or self.run.counts.records > 0,
            )
            verdict.baseline_runs = list(baseline.run_ids)
            self.run.verdict = verdict
        except Exception as exc:
            reason = f"The checks failed ({type(exc).__name__}: {exc}); holding to be safe."
            self.run.verdict = Verdict(
                status=VerdictStatus.HOLD,
                reasons=[reason],
                counts={Severity.HOLD.value: 1},
            )
            raise

    def _finish_report(self) -> None:
        """Write report.html and summary.json (architecture 12.1, 13.1, 13.2)."""
        settings = self.settings
        report_dir = settings.report_dir or Path(settings.history.path) / "reports"
        html_path, json_path = report_paths(report_dir, self.run)
        history: list[Run] = []
        if self.store is not None:
            history = list(reversed(self._store_call("list_runs", self.run.name, limit=30)))
        files = {"report": str(html_path), "summary": str(json_path)}
        html = render_html(self.run, history=history, bad_events=self.bad_events, files=files)
        write_html(html_path, html)
        self.run.report_path = str(html_path)
        write_summary(self.run, json_path)

    def _finish_alerts(self) -> None:
        """Send alerts when the verdict is in ``alerts.on``; failures are counted, not raised."""
        a = self.settings.alerts
        results = send_alerts(self.run, on=list(a.on), channels=list(a.channels) or None)
        failed = {name: why for name, why in results.items() if why != "ok"}
        for name, why in failed.items():
            self._monitor_error(f"alert {name}", AlertError(why))
        if failed and self.store is not None:
            self._store_call("finish_run", self.run)  # keep the stored count of errors right

    def _finish_overhead(self) -> None:
        if self._overhead_ms:
            data = self._overhead_ms
            self.run.overhead_ms_p50 = round(statistics.median(data), 4)
            p95 = statistics.quantiles(data, n=20)[18] if len(data) > 1 else data[0]
            self.run.overhead_ms_p95 = round(p95, 4)

    def _step(self, where: str, fn: Callable[[], object]) -> bool:
        try:
            fn()
        except Exception as exc:
            self._monitor_error(where, exc)
            return False
        return True

    # --- helpers ------------------------------------------------------------------------
    def add_browser_seconds(self, seconds: float, *, domain: str | None = None) -> None:
        """Account browser time for the cost model (architecture 11.2); never raises.

        Time given with a ``domain`` is charged to it; other time is spread over domains by
        their share of document responses.
        """
        try:
            with self._lock:
                self.meter.add_browser_seconds(float(seconds), domain=domain)
        except Exception as exc:
            self._monitor_error("add_browser_seconds", exc)

    def add_blocked(self, count: int = 1, *, bytes_saved_estimate: int = 0) -> None:
        """Count requests the waste cutter aborted (architecture 11.3); never raises.

        Blocked requests are not response events: they cost nothing and appear only as
        ``waste.blocked_requests`` and the estimated ``waste.bytes_saved_estimate``.
        """
        try:
            with self._lock:
                self.meter.add_blocked(int(count), bytes_saved_estimate=int(bytes_saved_estimate))
        except Exception as exc:
            self._monitor_error("add_blocked", exc)

    def add_deduped(self, count: int = 1) -> None:
        """Count requests the in-run URL dedupe skipped (``waste.deduped_requests``); never raises.

        A skipped request is not a response event and costs nothing.
        """
        try:
            with self._lock:
                self.meter.add_deduped(int(count))
        except Exception as exc:
            self._monitor_error("add_deduped", exc)

    def monitor_error(self, where: str, exc: BaseException) -> None:
        """Count a failure inside an integration hook (fail open, architecture 14).

        Increments ``counts.monitor_errors`` and logs once per (where, exception type) per
        minute.
        """
        self._monitor_error(where, exc)

    def _monitor_error(self, where: str, exc: BaseException) -> None:
        with self._lock:
            self.run.counts.monitor_errors += 1
        self._log.warn(where, exc)

    @property
    def verdict(self) -> Verdict:
        """The run's verdict.

        Before ``finish`` (inside the with-block) it is a hold that says the run has not
        finished: no check against history has run yet, so nothing is known that could be
        published on.
        """
        return self.run.verdict

    def report_path(self) -> Path | None:
        """Path of the HTML report written by ``finish``, if any."""
        return Path(self.run.report_path) if self.run.report_path else None


_LABEL_WORDS = {
    GuardLabel.BLOCK: "Blocked",
    GuardLabel.CHALLENGE: "Challenge page",
    GuardLabel.CAPTCHA: "CAPTCHA page",
    GuardLabel.CONSENT: "Consent wall",
    GuardLabel.LOGIN: "Login wall",
    GuardLabel.RATE_LIMIT: "Rate limited",
    GuardLabel.EMPTY: "Empty page",
    GuardLabel.REDIRECT: "Redirected away",
    GuardLabel.ERROR_PAGE: "Error page",
    GuardLabel.ERROR: "Request failed",
    GuardLabel.UNKNOWN: "Unreadable response",
}


def _guard_hook(w: Watch, event: ResponseEvent, ctx: ResponseContext) -> None:
    rules = w.guard_rules
    if rules is None or (event.error is not None and event.status is None):
        return
    baseline = ctx.meta.get("baseline_p50_bytes")
    if baseline is None and event.resource_type == ResourceType.DOCUMENT:
        baseline = w.size_baseline(event.domain, ctx.raw_url)
    _, result = classify_body(
        rules,
        status=event.status,
        headers=ctx.raw_headers,
        body=ctx.body,
        request_url=ctx.raw_url,
        final_url=ctx.raw_final_url,
        window_bytes=w.settings.guard.body_window_bytes,
        baseline_p50_bytes=baseline if isinstance(baseline, int) else None,
        transport_error=event.error is not None,
        body_seen=ctx.meta.get("body_seen") is not False,
        total_bytes=event.body_bytes,
    )
    if result.rule_id == EMPTY_BODY_RULE and (
        event.resource_type != ResourceType.DOCUMENT or event.method != "GET"
    ):
        # No byte in answer to a beacon, a HEAD or a POST is how those go. Only a page that
        # was asked for and came back with nothing is an empty page.
        result = GuardResult()
    if event.method == "HEAD" and result.label == GuardLabel.EMPTY:
        result = GuardResult()  # the answer to a HEAD has no body, whatever its headers say
    event.guard = result


def _guard_finding(event: ResponseEvent) -> Finding | None:
    """A response-scope ``guard.<label>`` finding (info) for every non-ok label."""
    label = event.guard.label
    if label == GuardLabel.OK:
        return None
    vendor = f" ({event.guard.vendor})" if event.guard.vendor else ""
    return Finding(
        run_id=event.run_id,
        scope=FindingScope.RESPONSE,
        ref=event.event_id,
        check=f"guard.{label.value}",
        severity=Severity.INFO,
        message=f"{_LABEL_WORDS.get(label, label.value)}{vendor}: {event.url}",
        observed=event.status,
        rule_id=event.guard.rule_id,
    )


def _checks_hook(w: Watch, record: Record) -> None:
    if w.checker is None:
        return
    try:
        checked = w.checker.check(record.data, run_id=record.run_id, record_id=record.record_id)
    except Exception:
        w.checks_failed = True  # the verdict fails closed
        raise
    record.data = checked.data
    record.findings = checked.findings
    record.fixes = checked.fixes
    record.usable = checked.usable
    record.dedupe_key = checked.dedupe_key


def _cost_hook(w: Watch, event: ResponseEvent, _ctx: ResponseContext) -> None:
    event.cost = w.meter.add(event)


def _body_len(body: bytes | str | None) -> int:
    if body is None:
        return 0
    if isinstance(body, str):
        return len(body.encode("utf-8", errors="replace"))
    return len(body)


def _bytes_source(value: str | BytesSource) -> BytesSource:
    try:
        return BytesSource(value)
    except ValueError:
        return BytesSource.UNKNOWN


def _resource_type(value: str | ResourceType) -> ResourceType:
    try:
        return ResourceType(value)
    except ValueError:
        return ResourceType.OTHER


def _error_info(error: BaseException | None) -> ErrorInfo | None:
    if error is None:
        return None
    return ErrorInfo(type=type(error).__name__, message=redact_url(str(error))[:300])


def _describe(where: str, exc: BaseException) -> str:
    return f"{where}: {type(exc).__name__}: {exc}"[:300]


@contextmanager
def watch(
    name: str = "default",
    *,
    rules: str | Path | DataRules | None = None,
    config: str | Path | None = None,
    settings: Settings | None = None,
    integration: str = "manual",
) -> Iterator[Watch]:
    """The 5-minute path: wrap a scraper run.

    Usage::

        with scrapewatch.watch("books", rules="rules.yml") as w:
            ...  # scrape; integrations call w.record_response / w.record_record
        print(w.verdict.status)

    On exit the run is finished (``crashed=True`` if an exception propagated) and the
    exception is re-raised. Monitoring errors never raise.
    """
    rules_obj = rules if isinstance(rules, DataRules) else None
    rules_path = None if isinstance(rules, DataRules) else rules
    if settings is None:
        overrides: dict[str, Any] = {}
        if name != "default":
            overrides["name"] = name
        if rules_path is not None:
            overrides["rules"] = rules_path
        settings = load_settings(config, overrides=overrides)
    else:
        updates: dict[str, Any] = {}
        if name != "default":
            updates["name"] = name
        if rules_path is not None:
            updates["rules"] = Path(rules_path)
        if updates:
            settings = settings.model_copy(update=updates)
    w = Watch(settings, integration=integration, rules=rules_obj)
    w.start()
    try:
        yield w
    except BaseException:
        w.finish(crashed=True)
        raise
    w.finish()
