"""All-pairs case generation: every value of one factor meets every value of every other.

``all_pairs(factors, seed=...)`` returns cases (one value per factor) such that every pair of
values of two different factors appears in at least one case, unless ``valid`` rules the pair
out. The search is greedy and seeded, so the same factors and seed always give the same cases.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any

Case = dict[str, Any]
Pair = tuple[str, Any, str, Any]
Valid = Callable[[Mapping[str, Any]], bool]


def _always(_case: Mapping[str, Any]) -> bool:
    return True


def feasible_pairs(factors: Mapping[str, Sequence[Any]], valid: Valid = _always) -> set[Pair]:
    """Every pair of values of two factors that ``valid`` accepts on its own."""
    out: set[Pair] = set()
    for a, b in itertools.combinations(factors, 2):
        for va in factors[a]:
            for vb in factors[b]:
                if valid({a: va, b: vb}):
                    out.add((a, va, b, vb))
    return out


def pairs_of(case: Mapping[str, Any], names: Sequence[str]) -> set[Pair]:
    """The pairs one case covers, in the factor order of ``names``."""
    return {(a, case[a], b, case[b]) for a, b in itertools.combinations(names, 2)}


def all_pairs(
    factors: Mapping[str, Sequence[Any]],
    *,
    seed: int,
    valid: Valid = _always,
    tries: int = 40,
) -> list[Case]:
    """Cases covering every feasible pair. ``valid`` must accept partial cases it can extend.

    ``valid`` is called with partial cases (some factors missing) while a case is built and
    must return False only when the values present already exclude each other.
    """
    names = list(factors)
    place = {name: i for i, name in enumerate(names)}
    rng = random.Random(seed)
    todo = feasible_pairs(factors, valid)
    cases: list[Case] = []
    while todo:
        best: Case | None = None
        best_gain = -1
        start_pairs = sorted(todo, key=repr)
        for _ in range(tries):
            a, va, b, vb = rng.choice(start_pairs)
            case: Case = {a: va, b: vb}
            order = [n for n in names if n not in case]
            rng.shuffle(order)
            ok = True
            for name in order:
                options = [v for v in factors[name] if valid({**case, name: v})]
                if not options:
                    ok = False
                    break
                rng.shuffle(options)

                def gain(
                    v: Any, name: str = name, case: Case = case, todo: set[Pair] = todo
                ) -> int:
                    mine = place[name]
                    return sum(
                        1
                        for other, ov in case.items()
                        if ((name, v, other, ov) if mine < place[other] else (other, ov, name, v))
                        in todo
                    )

                case[name] = max(options, key=gain)
            if not ok:
                continue
            got = len(pairs_of(case, names) & todo)
            if got > best_gain:
                best, best_gain = case, got
        if best is None or best_gain <= 0:
            # A pair no full case can hold: leave it out rather than loop for ever.
            todo.discard(start_pairs[0])
            continue
        cases.append({n: best[n] for n in names})
        todo -= pairs_of(best, names)
    return cases


def uncovered(
    cases: Sequence[Mapping[str, Any]],
    factors: Mapping[str, Sequence[Any]],
    valid: Valid = _always,
) -> set[Pair]:
    """Feasible pairs that no case holds (empty when the cases cover every pair)."""
    names = list(factors)
    left = feasible_pairs(factors, valid)
    for case in cases:
        left -= pairs_of(case, names)
    return left
