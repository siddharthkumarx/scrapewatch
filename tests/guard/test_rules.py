"""Guard rules: every fixture classifies as expected, every rule has a fixture, rules are safe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scrapewatch import _yaml
from scrapewatch.guard.classify import classify_features
from scrapewatch.guard.features import MARKER_SNIPPET_MAX, Features
from scrapewatch.guard.rules import (
    BUNDLED_RULES,
    bundled_rules,
    rule_fixture_paths,
    validate_rules_file,
)

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_FILES = sorted(FIXTURES.glob("*.yml"))


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = _yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def _keys(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [str(k) for k in node] + [k for v in node.values() for k in _keys(v)]
    if isinstance(node, list):
        return [k for v in node for k in _keys(v)]
    return []


@pytest.mark.parametrize("path", FIXTURE_FILES, ids=[p.name for p in FIXTURE_FILES])
def test_fixture_classifies_as_expected(path: Path) -> None:
    data = _load(path)
    features = Features.model_validate(data["features"])
    result = classify_features(features, bundled_rules())
    expect = data["expect"]
    assert result.label.value == expect["label"], result.signals
    if "vendor" in expect:
        assert result.vendor == expect["vendor"]
    if "rule_id" in expect:
        assert result.rule_id == expect["rule_id"]


@pytest.mark.parametrize("path", FIXTURE_FILES, ids=[p.name for p in FIXTURE_FILES])
def test_fixture_is_safe_to_commit(path: Path) -> None:
    data = _load(path)
    assert set(data) <= {"rule", "expect", "features"}
    assert "body" not in _keys(data), "fixtures never hold a page body"
    features = data["features"]
    for marker in features.get("markers", []):
        assert len(marker) <= MARKER_SNIPPET_MAX
    assert len(features.get("body_window") or "") <= MARKER_SNIPPET_MAX
    assert len(features.get("title") or "") <= MARKER_SNIPPET_MAX


def test_every_rule_has_a_fixture() -> None:
    mapping = rule_fixture_paths(bundled_rules(), FIXTURES)
    missing = [rule_id for rule_id, paths in mapping.items() if not paths]
    assert missing == [], f"rules without a fixture: {missing}"


def test_bundled_rules_file_is_valid() -> None:
    assert validate_rules_file(BUNDLED_RULES) == []
    rules = bundled_rules()
    assert rules.rules_version
    assert len({r.id for r in rules.rules}) == len(rules.rules)


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "docs").is_dir(),
    reason="needs docs/ of the repository, which the sdist does not hold",
)
def test_docs_list_every_rule() -> None:
    doc = (Path(__file__).parents[2] / "docs" / "guard-rules.md").read_text(encoding="utf-8")
    missing = [r.id for r in bundled_rules().rules if f"`{r.id}`" not in doc]
    assert missing == []
    assert bundled_rules().rules_version in doc


def test_rules_version() -> None:
    assert bundled_rules().rules_version == "2026.12.5"


def test_public_files_quote_the_rule_count_and_version() -> None:
    """README.md says how many rules the version has (W-23 of the 11 Dec audit: a typed 33
    stayed after the file grew)."""
    import re

    from scrapewatch import __version__

    rules = bundled_rules()
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text("utf-8")
    counts = re.findall(r"(\d+) rules in " + re.escape(__version__), readme)
    assert counts, "README names no rule count for this version"
    assert set(counts) == {str(len(rules.rules))}
    assert f"rules {rules.rules_version}, {len(rules.rules)} rules" in readme or not re.search(
        r"Until " + re.escape(__version__) + r" is on PyPI", readme
    )
