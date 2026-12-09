"""The real-data rule for public files (docs/decisions.md D24).

Every number, row and picture in the public files comes from a committed run, so the words
that would announce made-up content never appear there: not in README.md, CHANGELOG.md,
CONTRIBUTING.md, docs/, recipes/, the text of any SVG, nor (when tesseract is installed) the
text of any PNG.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BANNED = re.compile(
    r"\b(?:examples?|samples?|illustrative|synthetic|invented|dumm(?:y|ies)|placeholders?"
    r"|mock\s+data|demo\s+data|fakes?|faked|lorem)\b",
    re.IGNORECASE,
)
TEXT_SUFFIXES = {".md", ".py", ".sh", ".yml", ".yaml", ".toml", ".txt", ".cff", ".json", ".svg"}
READABLE_ATTRIBUTES = {"aria-label", "aria-description", "alt", "title"}
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"}


def _files(*roots: str) -> list[Path]:
    out: list[Path] = []
    for name in roots:
        path = ROOT / name
        if path.is_file():
            out.append(path)
        elif path.is_dir():
            out += [
                p
                for p in sorted(path.rglob("*"))
                if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(ROOT).parts)
            ]
    return out


def _all(suffix: str) -> list[Path]:
    """Files of one kind at the top level and in the public directories."""
    found = {*ROOT.glob(f"*{suffix}")}
    for name in ("docs", "assets", "recipes", ".github", "proof"):
        found |= set((ROOT / name).rglob(f"*{suffix}"))
    return sorted(p for p in found if not SKIP_DIRS.intersection(p.relative_to(ROOT).parts))


def _hits(text: str) -> list[str]:
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in BANNED.finditer(line):
            hits.append(f"line {n}: {m.group(0)!r} in {line.strip()[:120]!r}")
    return hits


PUBLIC = _files("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "docs", "recipes")


def test_the_public_file_set_is_not_empty() -> None:
    names = {p.relative_to(ROOT).as_posix() for p in PUBLIC}
    assert "README.md" in names
    assert any(n.startswith("docs/") for n in names)
    assert any(n.startswith("recipes/") for n in names)


@pytest.mark.parametrize("path", PUBLIC, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_public_file_has_no_banned_word(path: Path) -> None:
    rel = path.relative_to(ROOT).as_posix()
    assert not BANNED.search(rel), f"banned word in the file name {rel}"
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return
    hits = _hits(path.read_text("utf-8"))
    assert not hits, f"{rel}: " + "; ".join(hits)


def _svg_text(path: Path) -> str:
    """Every text node and attribute value a reader or screen reader can meet."""
    root = ET.parse(path).getroot()
    parts: list[str] = []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "style":
            continue  # CSS and embedded fonts, not text
        parts += [el.text or "", el.tail or ""]
        parts += [v for k, v in el.attrib.items() if k in READABLE_ATTRIBUTES]
    return "\n".join(parts)


@pytest.mark.parametrize("path", _all(".svg"), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_svg_text_has_no_banned_word(path: Path) -> None:
    hits = _hits(_svg_text(path))
    assert not hits, f"{path.relative_to(ROOT)}: " + "; ".join(hits)


@pytest.mark.parametrize("path", _all(".png"), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_png_text_has_no_banned_word(path: Path) -> None:
    tesseract = shutil.which("tesseract")
    if tesseract is None:
        pytest.skip("tesseract is not installed; the PNG text is checked where it is")
    text = subprocess.run(
        [tesseract, str(path), "-", "--psm", "3"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    hits = _hits(text)
    assert not hits, f"{path.relative_to(ROOT)}: " + "; ".join(hits)


def test_the_pattern_catches_each_word() -> None:
    for word in (
        "Example",
        "examples",
        "sample",
        "Samples",
        "illustrative",
        "synthetic",
        "invented",
        "dummy",
        "placeholder",
        "mock data",
        "demo  data",
        "fake",
        "Lorem",
    ):
        assert BANNED.search(f"a {word} here"), word
    for fine in ("such as", "sampled", "counterexample", "exemplary"):
        assert not BANNED.search(f"a {fine} here"), fine
