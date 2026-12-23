"""The factory keeps its promise: every pair of two factor values is in at least one case."""

from __future__ import annotations

from typing import Any

import pytest

from . import files, pages
from .pairs import all_pairs, feasible_pairs, uncovered


def test_all_pairs_covers_every_pair_and_is_repeatable() -> None:
    factors: dict[str, tuple[Any, ...]] = {"a": (1, 2, 3), "b": ("x", "y"), "c": (True, False)}
    cases = all_pairs(factors, seed=7)
    assert uncovered(cases, factors) == set()
    assert cases == all_pairs(factors, seed=7)
    assert len(cases) < 3 * 2 * 2  # fewer cases than the full product


def test_all_pairs_leaves_out_only_what_valid_rules_out() -> None:
    factors: dict[str, tuple[Any, ...]] = {"a": (1, 2), "b": (1, 2), "c": (1, 2)}

    def valid(case: Any) -> bool:
        return not (case.get("a") == 1 and case.get("b") == 1)

    cases = all_pairs(factors, seed=1, valid=valid)
    assert all(valid(c) for c in cases)
    assert ("a", 1, "b", 1) not in feasible_pairs(factors, valid)
    assert uncovered(cases, factors, valid) == set()


def test_good_pages_cover_every_pair() -> None:
    combos = pages.good_combos()
    assert uncovered(combos, pages.GOOD_FACTORS, pages._good_valid) == set()


def test_bad_pages_cover_every_pair() -> None:
    combos = pages.bad_combos()
    assert uncovered(combos, pages.BAD_FACTORS, pages._bad_valid) == set()


def test_every_refusal_meets_every_status() -> None:
    seen = {(c.kind, c.status) for c in pages.bad_cases()}
    for kind in pages.REFUSAL_KINDS:
        for status in (200, 202, 403, 429, 503):
            assert (kind, status) in seen


@pytest.mark.parametrize("good", [True, False])
def test_files_cover_every_pair(good: bool) -> None:
    cases = files.good_cases() if good else files.bad_cases()
    factors = files.GOOD_FACTORS if good else files.BAD_FACTORS
    assert uncovered([c.factors for c in cases], factors, files._valid) == set()


def test_every_two_defects_share_a_file_unless_they_cannot() -> None:
    kinds = {c.kind for c in files.bad_cases()}
    assert set(files.DEFECTS) <= kinds  # each defect alone
    pairs = {k for k in kinds if "+" in k}
    assert pairs == {v for v in files.BAD_FACTORS["defects"] if "+" in v}
    assert "half_rows+price_x100" in pairs
    assert "one_row+no_row" not in pairs  # no rows leaves nothing to be the one row


def test_the_cases_are_the_same_on_every_run() -> None:
    first = [(c.id, c.status, c.headers, c.body) for c in pages.all_cases()]
    again = [(c.id, c.status, c.headers, c.body) for c in pages.all_cases()]
    assert first == again
    assert [c.factors for c in files.all_cases()] == [c.factors for c in files.all_cases()]
