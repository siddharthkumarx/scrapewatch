"""The wheel and sdist (build item 25): data files, metadata, and the pinned PyPI README."""

from __future__ import annotations

import email
import importlib.util
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

import pytest
from trove_classifiers import classifiers as known_classifiers

from scrapewatch import __version__

ROOT = Path(__file__).resolve().parents[1]
DATA_FILES = (
    "scrapewatch/py.typed",
    "scrapewatch/guard/rules/guard-rules.yml",
    "scrapewatch/waste/trackers.txt",
    "scrapewatch/report/templates/base.html",
)


def _hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("hatch_build", ROOT / "hatch_build.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-d", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return out


def _wheel(dist: Path) -> Path:
    (wheel,) = dist.glob("scrapewatch-*.whl")
    return wheel


def _metadata(dist: Path) -> email.message.Message:
    with zipfile.ZipFile(_wheel(dist)) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
        return email.message_from_bytes(zf.read(name))


def test_wheel_has_the_data_files_and_no_tests(dist: Path) -> None:
    with zipfile.ZipFile(_wheel(dist)) as zf:
        names = set(zf.namelist())
    for f in DATA_FILES:
        assert f in names, f
    assert not any(n.startswith("tests/") or "__pycache__" in n for n in names)
    entry = next(n for n in names if n.endswith(".dist-info/entry_points.txt"))
    with zipfile.ZipFile(_wheel(dist)) as zf:
        assert "scrapewatch = scrapewatch.cli.main:main" in zf.read(entry).decode()


def test_sdist_builds_the_same_wheel_inputs(dist: Path) -> None:
    (sdist,) = dist.glob("scrapewatch-*.tar.gz")
    with tarfile.open(sdist) as tf:
        names = {n.split("/", 1)[1] for n in tf.getnames() if "/" in n}
    for f in ("hatch_build.py", "README.md", "LICENSE", "CHANGELOG.md", "pyproject.toml"):
        assert f in names, f
    for f in DATA_FILES:
        assert f"src/{f}" in names, f
    # Root files only, no battle tests (the battle package is not shipped), no .gitkeep.
    assert [n for n in names if n.endswith("README.md") and not n.startswith("tests/")] == [
        "README.md"
    ]
    assert not any(n.startswith("tests/battle_suite") or "battle" in n for n in names)
    # Tests of docs/, recipes/, scripts/ and the build cannot pass without the repository.
    for f in ("commit_policy", "packaging", "public_words", "recipes", "release_check"):
        assert f"tests/test_{f}.py" not in names, f
    assert not any(n.startswith(("docs/", "recipes/", "scripts/")) for n in names)
    assert "tests/factory/pages.py" in names
    assert "tests/cli/test_new_user.py" in names
    assert not any(n.endswith(".gitkeep") for n in names)
    with zipfile.ZipFile(_wheel(dist)) as zf:
        assert not any(n.endswith(".gitkeep") for n in zf.namelist())


def test_the_lock_and_the_package_name_the_same_python() -> None:
    """W-33 of the 11 December audit: both say >=3.11; the lock resolves for 3.11.5 on."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    assert lock["requires-python"] == project["project"]["requires-python"] == ">=3.11"
    assert project["tool"]["uv"]["environments"] == ["python_full_version >= '3.11.5'"]


def test_the_readme_types_no_coverage_number() -> None:
    """W-34: a typed coverage badge went stale once (98.8% beside a measured 95%)."""
    readme = (ROOT / "README.md").read_text("utf-8").lower()
    assert "badge/coverage" not in readme
    assert "coverage-" not in readme


def test_metadata_for_search(dist: Path) -> None:
    meta = _metadata(dist)
    assert meta["Name"] == "scrapewatch"
    assert meta["Version"] == __version__
    assert meta["Requires-Python"] == ">=3.11"
    assert meta["License-Expression"] == "MIT"
    assert meta["Author"] == "Siddharth Kumar"
    assert "block, captcha and rate-limit responses" in meta["Summary"]
    urls = {u.split(",", 1)[0]: u.split(", ", 1)[1] for u in meta.get_all("Project-URL") or []}
    assert set(urls) >= {"Homepage", "Documentation", "Changelog", "Issues", "Source"}
    assert all(
        u.startswith("https://github.com/siddharthkumarx/scrapewatch") for u in urls.values()
    )
    classifiers = meta.get_all("Classifier") or []
    assert classifiers
    unknown = [c for c in classifiers if c not in known_classifiers]
    assert not unknown, unknown
    assert "web scraping" in meta["Keywords"]


def test_pypi_readme_is_pinned_to_the_tag(dist: Path) -> None:
    meta = _metadata(dist)
    assert meta["Description-Content-Type"] == "text/markdown"
    body = meta.get_payload()
    assert isinstance(body, str)
    readme = (ROOT / "README.md").read_text("utf-8")
    assert body.strip().splitlines()[0] == readme.strip().splitlines()[0]
    tag = _hook().tag_for(__version__)
    for target in ("](docs/", '="docs/', "](recipes/", "](LICENSE)"):
        assert target not in body, target
    if "docs/images/" in readme:
        assert (
            f"https://raw.githubusercontent.com/siddharthkumarx/scrapewatch/{tag}/docs/images/"
            in body
        )


@pytest.mark.parametrize(
    ("version", "tag"),
    [
        ("0.1.0", "v0.1.0"),
        ("0.1.0rc1", "v0.1.0-rc1"),
        ("1.2.3b2", "v1.2.3-b2"),
        ("0.1.1.dev0", "main"),
        ("0.1.0+local", "main"),
        ("weird", "main"),
    ],
)
def test_tag_for(version: str, tag: str) -> None:
    assert _hook().tag_for(version) == tag


def test_pin_links_rewrites_only_relative_targets() -> None:
    pin = _hook().pin_links
    text = (
        "![hero](docs/images/hero.svg) [rules](./docs/guard-rules.md#table) "
        '<img src="assets/a.png">'
        ' [site](https://steadydata.co) [top](#install) <a href="mailto:hello@steadydata.co">m</a>'
    )
    out = pin(text, "0.1.0")
    raw = "https://raw.githubusercontent.com/siddharthkumarx/scrapewatch/v0.1.0/"
    blob = "https://github.com/siddharthkumarx/scrapewatch/blob/v0.1.0/"
    assert f"![hero]({raw}docs/images/hero.svg)" in out
    assert f"[rules]({blob}docs/guard-rules.md#table)" in out
    assert f'<img src="{raw}assets/a.png">' in out
    assert "[site](https://steadydata.co)" in out
    assert "[top](#install)" in out
    assert 'href="mailto:hello@steadydata.co"' in out


def test_release_tag_matches_the_version() -> None:
    """release.yml refuses a tag that is not tag_for(version); this is the same mapping."""
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8")
    assert "tag_for" in workflow
    assert _hook().read_version(ROOT) == __version__
