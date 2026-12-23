"""The work of ``test_fixed_part.py``, as a program: label the pages or check a share of files.

``python -m tests.factory.fixed pages`` prints what the guard says about every factory page;
``python -m tests.factory.fixed files I N`` checks share ``I`` of ``N`` of the files the
fixed part holds (every bad file 0.2.0 published, and the good ones). The test starts three
of these side by side, which keeps it under 30 seconds on a machine with two cores.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from scrapewatch.guard.classify import classify

from . import files, pages
from .score import run_file

KNOWN_FILE = Path(__file__).parent / "known.json"
# The "million rows" file, made small: 4,100 rows are over ten times the usual 400, enough for
# the hold above ten times the baseline. The true size is run by ``python -m tests.factory``.
BIG_ROWS = 4100


def known() -> dict[str, Any]:
    """The lists of ``known.json``."""
    loaded: dict[str, Any] = json.loads(KNOWN_FILE.read_text(encoding="utf-8"))
    return loaded


def page_labels() -> dict[str, dict[str, Any]]:
    """Per page id: whether it is good, its kind and the guard's label."""
    out: dict[str, dict[str, Any]] = {}
    for case in pages.all_cases():
        result = classify(
            status=case.status,
            headers=case.headers,
            body=case.body,
            url=case.url,
            final_url=case.final_url,
        )
        out[case.id] = {"good": case.good, "kind": case.kind, "label": result.label.value}
    return out


def fixed_files() -> list[files.FileCase]:
    """Every bad file 0.2.0 published, and every good file."""
    wanted = set(known()["files"]["published_though_bad_in_0_2_0"])
    return [c for c in files.all_cases() if c.good or c.id in wanted]


def file_results(share: int, shares: int) -> dict[str, dict[str, Any]]:
    """Per file id of one share: what the publish gate did with it.

    The files of one history go to one share, so no history is built twice.
    """
    cases = fixed_files()
    keys = sorted({files.history_key(c) for c in cases}, key=repr)
    mine = {key for i, key in enumerate(keys) if i % shares == share}
    out: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="scrapewatch-fixed-") as work:
        for case in cases:
            if files.history_key(case) not in mine:
                continue
            r = run_file(case, Path(work), big=BIG_ROWS)
            out[case.id] = {
                "good": case.good,
                "kind": case.kind,
                "history": case.history,
                "verdict": r.verdict,
                "published": r.published,
                "false_alarm": r.false_alarm,
            }
    return out


def main(argv: list[str] | None = None) -> int:
    """Print the JSON of one piece of work."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["pages"]:
        result = page_labels()
    elif args[:1] == ["files"] and len(args) == 3:
        result = file_results(int(args[1]), int(args[2]))
    else:
        print("usage: python -m tests.factory.fixed pages | files SHARE SHARES", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
