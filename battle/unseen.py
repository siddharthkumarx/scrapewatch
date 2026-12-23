"""Which pages count as unseen (W-07 of the 11 December 2026 audit).

A rate measured on pages the rules were fixed on says how well the fixes fit those pages. A
rate that says how the guard does on the web needs pages nothing was fitted to. This module
is the rule, in code, for which pages those are, so that no one decides it run by run:

1. **The site is new to the battle.** No stored run that started before this one read a page
   of the host. A host that was listed earlier and never answered was seen by no one and
   stays new. (Stricter than needed, on purpose: a site first read after the rules were last
   changed could count too, but "last changed" is a date a person would have to vouch for.)
2. **The labels are the run's own.** A stored run scored again with newer rules is never
   unseen: those rules were written after its pages were read.
3. **The truth was not decided after seeing the label.** A page whose truth comes from a
   review label counts only when that label carries ``by`` and ``at`` (who decided, and
   when); the review queue no longer shows the guard's label.

``block()`` scores the unseen pages with the same code as the whole run and returns the rates
beside the rule's own counts. It is part of every run file from the next run on; the published
runs do not have it and are not given one after the fact.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

RULE = (
    "a page counts as unseen when no earlier stored run read its site, the run's labels are "
    "the ones it read with (not a re-score), and a truth from review is signed (by, at)"
)


def was_read(site: dict[str, Any]) -> bool:
    """True when any page of the site got an answer, over httpx or in the browser."""
    return any(
        (p.get(reader) or {}).get("status") is not None
        for p in site.get("pages") or []
        for reader in ("httpx", "browser")
    )


def hosts_read_before(results: Path, run_id: str) -> set[str]:
    """Hosts that a stored run with an earlier id read (``results/<id>/sites/*.json``).

    Run ids are ``battle-<date>[-rN]`` and sort by time. A re-score folder inside a run is
    not a run. An unreadable site file counts as read: when in doubt a site is not new.
    """
    seen: set[str] = set()
    if not results.is_dir():
        return seen
    for run in sorted(p for p in results.glob("battle-*") if p.is_dir() and p.name < run_id):
        for f in sorted((run / "sites").glob("*.json")):
            try:
                site = json.loads(f.read_text("utf-8"))
            except (OSError, ValueError):
                seen.add(f.stem)
                continue
            if was_read(site):
                seen.add(str(site.get("host") or f.stem))
    return seen


def unsigned(label: dict[str, Any] | None) -> bool:
    """True for a review label that does not say who decided it and when."""
    return label is None or not (label.get("by") and label.get("at"))


def split(
    sites: Iterable[dict[str, Any]],
    seen_before: set[str],
    labels: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The sites, and of them the pages, that count as unseen; and why the others do not."""
    out: list[dict[str, Any]] = []
    why = {"sites_new": 0, "sites_seen_before": 0, "pages_unsigned_truth": 0}
    for site in sites:
        if site.get("host") in seen_before:
            why["sites_seen_before"] += 1
            continue
        why["sites_new"] += 1
        pages = []
        for page in site.get("pages") or []:
            key = page.get("review_key")
            if page.get("truth") is None and key in labels and unsigned(labels[key]):
                why["pages_unsigned_truth"] += 1
                continue
            pages.append(page)
        out.append({**site, "pages": pages})
    return out, why


def block(
    sites: list[dict[str, Any]],
    seen_before: set[str] | None,
    labels: dict[str, dict[str, Any]],
    score: Callable[[list[dict[str, Any]]], dict[str, Any]],
    *,
    rescored: bool = False,
) -> dict[str, Any]:
    """The ``unseen`` part of a run file: the rule, its counts and the two rates.

    ``score`` is the run's own scoring (``battle.metrics.compute`` with its other arguments
    bound), so unseen pages are judged exactly as all pages are. ``seen_before=None`` means
    the earlier runs could not be read: then nothing counts as unseen.
    """
    if rescored:
        return {"rule": RULE, "pages": 0, "why_none": "a re-scored run is never unseen"}
    if seen_before is None:
        return {"rule": RULE, "pages": 0, "why_none": "the earlier runs could not be read"}
    kept, why = split(sites, seen_before, labels)
    scored = score(kept)
    return {
        "rule": RULE,
        **why,
        "pages": scored["pages"]["scored"],
        "false_alarm": {k: scored["false_alarm"][k] for k in ("count", "base", "rate", "ci95")},
        "catch": {k: scored["catch"][k] for k in ("count", "base", "rate", "ci95")},
    }
