"""Baseline computation from past runs: those that passed, or (too few) passed or warned."""

from __future__ import annotations

import itertools
import statistics
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from scrapewatch.history.stats import FieldStats
from scrapewatch.history.store import HistoryStore
from scrapewatch.models import VerdictStatus

# A text field counts as new on every run when, in the median baseline run, more than this
# share of its most common values was seen in no other baseline run (a scrape time, a run id).
NEW_EVERY_RUN_SHARE = 0.5


class Baseline(BaseModel):
    """What batch checks compare against. Empty when fewer than ``min_runs`` runs exist.

    ``fields[name]`` holds medians across the baseline runs: ``coverage`` (0..1), ``p05``,
    ``p50``, ``p95``, ``mean``, ``numeric_share``, ``hist`` (``edges``: element-wise median
    of the runs' 10-bin quantile edges, ``shares``: mean share per bin), ``top_values``
    (the union of the runs' most common values), ``new_every_run`` (a text field whose values
    differ from run to run: a scrape time, a run id) and ``moving`` (a numeric field whose
    whole range moves from run to run: a clock, a counter).
    """

    model_config = ConfigDict(extra="forbid")
    run_ids: list[str] = Field(default_factory=list)
    candidate_runs: int = 0  # passing runs found (also when below min_runs)
    min_runs: int = 3
    warn_runs: int = 0  # of run_ids, the runs that ended in warn (see compute_baseline)
    row_count_median: float | None = None
    fields: dict[str, dict[str, Any]] = Field(default_factory=dict)
    previous_value_hashes: dict[str, str] = Field(default_factory=dict)
    # Of the previous run's records, the share (0..100) the run before it held too. Asked for
    # by rules without a ``key`` (``compute_baseline(..., shared=True)``); None otherwise.
    previous_shared_pct: float | None = None

    @property
    def available(self) -> bool:
        """True when at least one baseline run exists."""
        return bool(self.run_ids)


def compute_baseline(
    store: HistoryStore, name: str, *, n: int = 7, min_runs: int = 3, shared: bool = False
) -> Baseline:
    """Aggregate the last ``n`` passing runs of ``name``; empty Baseline below ``min_runs``.

    When fewer than ``min_runs`` runs passed, the last ``n`` runs that ended in pass or warn
    stand in, if there are ``min_runs`` of them (``warn_runs`` says how many warned). A feed
    with a small standing flaw warns on every run; without this it would never be compared
    with its history at all. A held run is never part of a baseline. ``shared``: also say
    how much of the previous run was in the run before it (``previous_shared_pct``).
    """
    runs = store.baseline_runs(name, n=n, passing_only=True)
    if len(runs) < min_runs:
        passed = len(runs)
        runs = store.baseline_runs(name, n=n, with_warn=True)
        if len(runs) < min_runs:
            return Baseline(candidate_runs=passed, min_runs=min_runs)
    run_ids = [r.run_id for r in runs]
    per_field = store.field_stats(run_ids)
    fields = {
        name: aggregate_field([stats[r] for r in run_ids if r in stats])
        for name, stats in per_field.items()
    }
    shared_pct: float | None = None
    if shared and len(run_ids) > 1:
        held = store.value_hash_count(run_ids[0])
        if held:
            shared_pct = store.shared_key_count(run_ids[0], run_ids[1]) / held * 100
    return Baseline(
        previous_shared_pct=shared_pct,
        run_ids=run_ids,
        candidate_runs=len(runs),
        min_runs=min_runs,
        warn_runs=sum(1 for r in runs if r.verdict.status == VerdictStatus.WARN),
        row_count_median=float(statistics.median(r.counts.records for r in runs)),
        fields=fields,
        previous_value_hashes=store.value_hashes(run_ids[0]),
    )


def _median(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return float(statistics.median(present)) if present else None


def aggregate_field(stats: list[FieldStats]) -> dict[str, Any]:
    """Medians across runs of one field's statistics (see :class:`Baseline`)."""
    out: dict[str, Any] = {
        "runs": len(stats),
        "coverage": _median([s.coverage for s in stats]),
        "numeric_share": _median(
            [
                (s.numeric_count / (s.count - s.null_count)) if s.count > s.null_count else None
                for s in stats
            ]
        ),
        "p05": _median([s.p05 for s in stats]),
        "p50": _median([s.p50 for s in stats]),
        "p95": _median([s.p95 for s in stats]),
        "mean": _median([s.mean for s in stats]),
        "distinct_count": _median([float(s.distinct_count) for s in stats]),
    }
    hists = [s.hist for s in stats if s.hist]
    if hists:
        width = len(hists[0]["edges"])
        same = [h for h in hists if len(h["edges"]) == width]
        edges = [statistics.median(h["edges"][i] for h in same) for i in range(width)]
        shares = []
        for i in range(width - 1):
            per_run = [h["counts"][i] / max(sum(h["counts"]), 1) for h in same]
            shares.append(statistics.fmean(per_run))
        out["hist"] = {"edges": [float(e) for e in edges], "shares": shares}
    top: dict[Any, int] = {}
    for s in stats:
        for value, count in s.top_values:
            top[value] = top.get(value, 0) + int(count)
    out["top_values"] = sorted(top, key=lambda v: (-top[v], str(v)))
    out["new_every_run"] = _new_every_run(stats)
    out["moving"] = _moving(stats)
    return out


def _new_every_run(stats: list[FieldStats]) -> bool:
    """True when the field's most common values differ from run to run."""
    tops = [{str(v): int(c) for v, c in s.top_values} for s in stats if s.top_values]
    if len(tops) < 2:
        return False
    shares = []
    for i, top in enumerate(tops):
        others: set[str] = set()
        for j, other in enumerate(tops):
            if j != i:
                others.update(other)
        shares.append(sum(c for v, c in top.items() if v not in others) / sum(top.values()))
    return statistics.median(shares) > NEW_EVERY_RUN_SHARE


def _moving(stats: list[FieldStats]) -> bool:
    """True when each run's numbers lie wholly above the run before (p05 above its p95)."""
    spans = sorted((s.p05, s.p95) for s in stats if s.p05 is not None and s.p95 is not None)
    if len(spans) < 2:
        return False
    return all(lo > prev_hi for (_, prev_hi), (lo, _) in itertools.pairwise(spans))
