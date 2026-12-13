"""Check that the tree is ready to be tagged as one version, or make it ready.

    python scripts/release_check.py 0.2.0                      # check; exit 1 with the reasons
    python scripts/release_check.py 0.2.0 --prepare 2026-12-14  # date it and drop the note

Ready means: ``src/scrapewatch/_version.py`` says the version, CHANGELOG.md has a heading
``## <version> (YYYY-MM-DD)`` with a real date, and README.md has no paragraph that starts
``**Until <version> is on PyPI.**`` (text that is true only while the version is not on PyPI;
public files carry no marker comments, so the lead itself is the marker). ``--prepare``
writes the date into the heading and removes that paragraph; the owner reviews the diff,
commits it and tags. release.yml runs the check on the tag, so a release cannot go out with
an undated CHANGELOG or a stale README note.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_VERSION = re.compile(r'__version__\s*=\s*"([^"]+)"')


def _heading(version: str) -> re.Pattern[str]:
    return re.compile(r"^## " + re.escape(version) + r"(?:\s+\(([^)\n]*)\))?[ \t]*$", re.M)


def _note(version: str) -> re.Pattern[str]:
    """The README paragraph that holds only until ``version`` is released, with its blank line."""
    lead = re.escape(f"**Until {version} is on PyPI.**")
    return re.compile(r"^" + lead + r".*?(?:\n[ \t]*\n|\n?\Z)", re.M | re.S)


def problems(root: Path, version: str) -> list[str]:
    """Every reason the tree at ``root`` is not ready to be tagged as ``version``."""
    out: list[str] = []
    m = _VERSION.search((root / "src" / "scrapewatch" / "_version.py").read_text("utf-8"))
    found = m.group(1) if m else None
    if found != version:
        out.append(f"_version.py says {found}, not {version}")
    head = _heading(version).search((root / "CHANGELOG.md").read_text("utf-8"))
    if head is None:
        out.append(f"CHANGELOG.md has no '## {version}' heading")
    else:
        try:
            dt.date.fromisoformat(head.group(1) or "")
        except ValueError:
            out.append(f"CHANGELOG.md heading of {version} has no date: '{head.group(0)}'")
    if _note(version).search((root / "README.md").read_text("utf-8")):
        out.append(f"README.md still has the paragraph 'Until {version} is on PyPI.'")
    return out


def prepare(root: Path, version: str, date: str) -> None:
    """Date the version's CHANGELOG heading and remove the README's pre-release paragraph."""
    dt.date.fromisoformat(date)
    path = root / "CHANGELOG.md"
    text, n = _heading(version).subn(f"## {version} ({date})", path.read_text("utf-8"), count=1)
    if n != 1:
        raise SystemExit(f"CHANGELOG.md has no '## {version}' heading")
    path.write_text(text, "utf-8")
    readme = root / "README.md"
    readme.write_text(_note(version).sub("", readme.read_text("utf-8")), "utf-8")


def main(argv: list[str], root: Path = ROOT) -> int:
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--prepare"):
        print(__doc__, file=sys.stderr)
        return 2
    if len(argv) == 4:
        prepare(root, argv[1], argv[3])
    found = problems(root, argv[1])
    for p in found:
        print(p, file=sys.stderr)
    if not found:
        print(f"ready to tag {argv[1]}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
