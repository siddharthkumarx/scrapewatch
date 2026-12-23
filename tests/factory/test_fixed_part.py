"""A fixed part of the factory in the normal tests (seed 1223, no network, under 30 s).

``known.json`` lists every case on which scrapewatch said ok to something that was not ok:
the ones 0.2.0 got wrong, and the ones that are still wrong. The tests hold both ends:

- a case that was fixed must stay fixed (the worst fault is "ok" on a page or a file that is
  not ok);
- a case that is still wrong is a known limit, listed by id. When a change catches one, the
  test fails and says to take it off the list, so the list never flatters;
- a good page or file that is told it is bad must be on the short list of known false
  alarms, and that list must not grow unseen.

Pages: all 1,175. Files: the 115 that 0.2.0 published though they were bad, and the 30 good
ones. The work runs in three programs side by side (``fixed.py``); the whole factory, with
its tables, is ``python -m tests.factory``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from scrapewatch.models import BAD_LABELS

from . import files, pages
from .fixed import known

KNOWN = known()
ROOT = Path(__file__).resolve().parents[2]
FILE_SHARES = 2
_BAD = frozenset(label.value for label in BAD_LABELS)
Results = dict[str, dict[str, Any]]


@pytest.fixture(scope="module")
def work() -> dict[str, Results]:
    """Start the page labels and the file checks side by side and wait for all of them."""
    assert KNOWN["seed"] == pages.SEED == files.SEED
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), *sys.path])}
    jobs = [["pages"], *(["files", str(i), str(FILE_SHARES)] for i in range(FILE_SHARES))]
    started = [
        subprocess.Popen(
            [sys.executable, "-m", "tests.factory.fixed", *job],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for job in jobs
    ]
    out: dict[str, Results] = {"pages": {}, "files": {}}
    for job, proc in zip(jobs, started, strict=True):
        stdout, stderr = proc.communicate(timeout=600)
        assert proc.returncode == 0, stderr.decode("utf-8", "replace")[-2000:]
        out[job[0]].update(json.loads(stdout))
    return out


def _kinds(ids: set[str], results: Results) -> str:
    counts = Counter(results[i]["kind"] for i in ids)
    listed = ", ".join(f"{kind} {n}" for kind, n in sorted(counts.items()))
    return f"{len(ids)} ({listed}): {sorted(ids)[:12]}"


def test_no_bad_page_is_called_ok_beyond_the_known_limits(work: dict[str, Results]) -> None:
    got = work["pages"]
    assert len(got) == 1175
    ok_now = {i for i, r in got.items() if not r["good"] and r["label"] not in _BAD}
    limits = set(KNOWN["pages"]["ok_though_bad_now"])
    assert not ok_now - limits, (
        f"bad pages that got ok and are not on the list: {_kinds(ok_now - limits, got)}"
    )
    assert not limits - ok_now, (
        f"caught now, take them off ok_though_bad_now in known.json: {_kinds(limits - ok_now, got)}"
    )


def test_every_bad_page_0_2_0_called_ok_is_caught_or_a_known_limit(
    work: dict[str, Results],
) -> None:
    got = work["pages"]
    found = set(KNOWN["pages"]["ok_though_bad_in_0_2_0"])
    assert len(found) == 318
    limits = set(KNOWN["pages"]["ok_though_bad_now"])
    missed = {i for i in found if got[i]["label"] not in _BAD}
    assert missed <= limits
    assert len(found - missed) == 283  # of the 318, the pages that are caught now
    # What is left is of three kinds, each a limit that docs/guard-rules.md states.
    assert Counter(got[i]["kind"] for i in limits) == {
        "json_empty": 16,
        "stale_cache": 14,
        "other_country": 8,
    }
    # Three of the 38 are pages 0.2.0 flagged, by a rule that was too wide and is narrower
    # now (it also raised false alarms): the price of the narrower rule, kept in sight.
    assert len(limits - found) == 3


def test_no_good_page_is_called_bad_beyond_the_known_false_alarms(
    work: dict[str, Results],
) -> None:
    got = work["pages"]
    flagged = {i for i, r in got.items() if r["good"] and r["label"] in _BAD}
    alarms = set(KNOWN["pages"]["said_bad_though_ok_now"])
    assert not flagged - alarms, f"new false alarms: {_kinds(flagged - alarms, got)}"
    assert not alarms - flagged, (
        "no false alarm any more, take them off said_bad_though_ok_now in known.json: "
        f"{_kinds(alarms - flagged, got)}"
    )
    assert len(alarms) == 13  # of 335 good pages; 76 with the rules of 0.2.0


def test_no_bad_file_0_2_0_published_goes_live_beyond_the_known_limits(
    work: dict[str, Results],
) -> None:
    got = work["files"]
    found = set(KNOWN["files"]["published_though_bad_in_0_2_0"])
    assert len(found) == 115
    assert found <= set(got)
    live = {i for i in found if got[i]["published"]}
    limits = set(KNOWN["files"]["published_though_bad_now"])
    assert not live - limits, f"bad files that went live again: {_kinds(live - limits, got)}"
    assert not limits - live, (
        "held now, take them off published_though_bad_now in known.json: "
        f"{_kinds(limits - live, got)}"
    )
    assert len(found - live) == 39  # of the 115, the files that no longer go live
    # A bad file that still passes without a word is a first run (nothing to compare with)
    # in all but two cases.
    silent = Counter(got[i]["history"] for i in live if got[i]["verdict"] == "pass")
    assert silent == {"first": 34, "steady": 2}


def test_no_good_file_is_held_or_warned_beyond_the_known_one(work: dict[str, Results]) -> None:
    good = {i: r for i, r in work["files"].items() if r["good"]}
    assert len(good) == 30
    alarms = {i for i, r in good.items() if r["false_alarm"]}
    assert alarms == set(KNOWN["files"]["good_but_not_passed_now"])
    assert not [i for i, r in good.items() if r["verdict"] in ("hold", "error")]
    assert all(r["published"] for r in good.values())
