"""The README's battle section is what the newest committed battle run says (docs/battle.md).

scripts/visuals/battle_visual.py writes the block from ``proof/runs/battle-*.json``; a
hand-edited number, or a new run without a rebuilt
README, fails here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "visuals"))

import battle_visual as bv  # noqa: E402


def test_a_rate_that_is_not_zero_never_reads_as_zero() -> None:
    assert bv.pct(0.0) == "0%"
    assert bv.pct(0.0004) == "0.04%"
    assert bv.pct(0.0001) == "0.01%"
    assert bv.pct(0.0024) == "0.2%"
    assert bv.pct(0.717) == "71.7%"


def test_readme_battle_block_matches_the_newest_run() -> None:
    found = bv.runs()
    assert found, "no committed battle run"
    current = bv.README.read_text("utf-8")
    assert current == bv.readme_text(
        current, bv.block(found[-1], bv.first_on_list(found, found[-1]))
    )


def test_battle_svg_describes_the_newest_run() -> None:
    latest = bv.runs()[-1]
    svg = (ROOT / "docs" / "images" / "battle.svg").read_text("utf-8")
    assert bv.esc(bv.alt_text(bv.load(latest))) in svg


def test_docs_battle_table_lists_every_run() -> None:
    doc = bv.DOC.read_text("utf-8")
    assert doc == bv.docs_text(doc, bv.history_table(bv.runs()))


def test_proof_table_and_csv_are_what_the_runs_say() -> None:
    import proof

    assert proof.main(["--check", "--no-picture"]) == 0


def test_proof_trend_svg_is_what_the_runs_say() -> None:
    pytest.importorskip("fontTools")
    import proof

    assert proof.main(["--check"]) == 0


def test_public_files_carry_no_html_comments() -> None:
    for path in (bv.README, bv.DOC, ROOT / "proof" / "README.md"):
        assert "<!--" not in path.read_text("utf-8"), path.name
