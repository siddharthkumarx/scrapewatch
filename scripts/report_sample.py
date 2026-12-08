"""Render the report of the golden test fixtures, for checking the report layout by eye.

A test helper only: the inputs are the hand-written fixtures in tests/fixtures/report/, not a
run, so the page carries a banner saying so, and its output is never committed. Pictures of
the report in the README and docs come from committed runs (checks/results/).

    uv run python scripts/report_sample.py /tmp/report-fixture.html
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scrapewatch.models import ResponseEvent, Run
from scrapewatch.report import render_html

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "report"
NOTICE = "Test fixture: hand-written numbers from tests/fixtures/report, not from a run."


def render() -> str:
    """The fixture report as HTML."""
    run = Run.model_validate_json((FIXTURES / "run_warn.json").read_text("utf-8"))
    history = [Run.model_validate(x) for x in json.loads((FIXTURES / "history.json").read_text())]
    events = [
        ResponseEvent.model_validate(x)
        for x in json.loads((FIXTURES / "bad_events.json").read_text("utf-8"))
    ]
    return render_html(
        run,
        history=history,
        bad_events=events,
        gate="Promoted to data/books.jsonl.",
        notice=NOTICE,
    )


def main(out: str) -> None:
    Path(out).write_text(render(), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
