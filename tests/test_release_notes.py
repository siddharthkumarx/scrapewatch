"""scripts/release_notes.py: the GitHub release body is the CHANGELOG section of the version."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import yaml

from scrapewatch import __version__

ROOT = Path(__file__).resolve().parents[1]


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "release_notes", ROOT / "scripts" / "release_notes.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_section_of_a_version() -> None:
    text = "# Changelog\n\n## Unreleased\n\n## 1.0.0 (2027-01-01)\n\n- a\n\n## 0.9.0\n\n- b\n"
    rn = _module()
    assert rn.section(text, "1.0.0") == "- a\n"
    assert rn.section(text, "0.9.0") == "- b\n"
    assert rn.section(text, "1.0") is None


def test_the_current_version_has_notes(capsys: object) -> None:
    rn = _module()
    assert rn.main(["release_notes.py", __version__]) == 0
    assert rn.main(["release_notes.py", "0.0.0"]) == 1


def test_citation_matches_the_package() -> None:
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text("utf-8"))
    assert cff["version"] == __version__
    assert cff["authors"][0]["family-names"] == "Kumar"
    assert cff["repository-code"] == "https://github.com/siddharthkumarx/scrapewatch"
