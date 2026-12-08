"""Print the CHANGELOG.md section of one version: the body of its GitHub release.

    python scripts/release_notes.py 0.1.0rc1 > notes.md

Exits 1 when CHANGELOG.md has no ``## <version>`` heading, so a release cannot go out without
its notes.
"""

from __future__ import annotations

import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section(text: str, version: str) -> str | None:
    """Lines under ``## <version>`` (any text may follow the version) up to the next ``## ``."""
    out: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            words = line[3:].split()
            inside = bool(words) and words[0] == version
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip() + "\n" if inside or out else None


def main(argv: list[str]) -> int:
    notes = section(CHANGELOG.read_text("utf-8"), argv[1])
    if notes is None:
        print(f"CHANGELOG.md has no section for {argv[1]}", file=sys.stderr)
        return 1
    sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
