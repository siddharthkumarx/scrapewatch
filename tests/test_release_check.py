"""scripts/release_check.py: a tag needs a dated CHANGELOG heading and no pre-release note."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from types import ModuleType

import pytest

from scrapewatch import __version__

ROOT = Path(__file__).resolve().parents[1]


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "release_check", ROOT / "scripts" / "release_check.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree(tmp_path: Path, changelog: str, readme: str, version: str = "1.0.0") -> Path:
    (tmp_path / "src" / "scrapewatch").mkdir(parents=True)
    (tmp_path / "src" / "scrapewatch" / "_version.py").write_text(f'__version__ = "{version}"\n')
    (tmp_path / "CHANGELOG.md").write_text(changelog, "utf-8")
    (tmp_path / "README.md").write_text(readme, "utf-8")
    return tmp_path


CHANGELOG = (
    "# Changelog\n\n## Unreleased\n\n## 1.0.0 (unreleased)\n\n- a\n\n## 0.9.0 (2027-01-01)\n"
)
README = (
    "# x\n\nInstall.\n\n**Until 1.0.0 is on PyPI.** pip gives 0.9.0;\ninstall from git.\n\n"
    "## Quick start\n"
)


def test_an_unreleased_tree_is_not_ready(tmp_path: Path) -> None:
    rc = _module()
    root = _tree(tmp_path, CHANGELOG, README)
    found = rc.problems(root, "1.0.0")
    assert len(found) == 2
    assert "no date" in found[0]
    assert "Until 1.0.0 is on PyPI" in found[1]
    assert rc.main(["release_check.py", "1.0.0"], root) == 1
    assert "_version.py says 1.0.0, not 1.0.1" in rc.problems(root, "1.0.1")


def test_prepare_dates_the_heading_and_drops_the_note(tmp_path: Path) -> None:
    rc = _module()
    root = _tree(tmp_path, CHANGELOG, README)
    assert rc.main(["release_check.py", "1.0.0", "--prepare", "2027-02-03"], root) == 0
    changelog = (root / "CHANGELOG.md").read_text("utf-8")
    assert "## 1.0.0 (2027-02-03)\n\n- a\n" in changelog
    assert "## 0.9.0 (2027-01-01)" in changelog  # other versions untouched
    assert (root / "README.md").read_text("utf-8") == "# x\n\nInstall.\n\n## Quick start\n"
    assert rc.problems(root, "1.0.0") == []


def test_the_citation_file_names_the_version_and_the_day_of_the_release(tmp_path: Path) -> None:
    """0.2.0 was released on 17 December with ``date-released`` of 9 December in it."""
    rc = _module()
    root = _tree(tmp_path, CHANGELOG, README)
    cff = root / "CITATION.cff"
    cff.write_text('title: "x"\nversion: "0.9.0"\ndate-released: "2027-01-01"\n', "utf-8")
    found = rc.problems(root, "1.0.0")
    assert "CITATION.cff says version 0.9.0" in found
    assert any("date-released 2027-01-01" in p for p in found)
    cff.write_text('title: "x"\nversion: "1.0.0"\ndate-released: "2027-01-01"\n', "utf-8")
    assert rc.main(["release_check.py", "1.0.0", "--prepare", "2027-02-03"], root) == 0
    assert cff.read_text("utf-8") == 'title: "x"\nversion: "1.0.0"\ndate-released: "2027-02-03"\n'
    cff.write_text('title: "x"\nversion: "1.0.0"\n', "utf-8")  # no date line at all
    assert any("date-released None" in p for p in rc.problems(root, "1.0.0"))


def test_prepare_refuses_a_bad_date_or_a_missing_heading(tmp_path: Path) -> None:
    rc = _module()
    root = _tree(tmp_path, CHANGELOG, README)
    with pytest.raises(ValueError, match="isoformat"):
        rc.prepare(root, "1.0.0", "3 February")
    with pytest.raises(SystemExit):
        rc.prepare(root, "2.0.0", "2027-02-03")
    assert rc.main(["release_check.py"], root) == 2


def test_the_repository_until_its_release(tmp_path: Path) -> None:
    """The tree as committed: prepared in a copy, it is ready to tag as the current version."""
    rc = _module()
    for name in ("CHANGELOG.md", "README.md"):
        shutil.copy(ROOT / name, tmp_path / name)
    (tmp_path / "src" / "scrapewatch").mkdir(parents=True)
    shutil.copy(ROOT / "src" / "scrapewatch" / "_version.py", tmp_path / "src" / "scrapewatch")
    rc.prepare(tmp_path, __version__, "2027-01-01")
    assert rc.problems(tmp_path, __version__) == []
    readme = (tmp_path / "README.md").read_text("utf-8")
    assert f"Until {__version__} is on PyPI" not in readme
    assert "\n\n\n" not in readme.split("## Quick start", 1)[0]
