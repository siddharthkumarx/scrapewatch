"""Run the whole factory and print the tables: ``python -m tests.factory`` from the repo root.

Options: ``--pages`` or ``--files`` for one half, ``--big N`` for the size of the large file
(default one million rows), ``--out DIR`` to also write ``pages.json`` and ``files.json`` with
every wrong answer.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import files, pages, score


def main(argv: list[str] | None = None) -> int:
    """Print the tables; exit 0 whatever they say (this measures, it does not judge)."""
    parser = argparse.ArgumentParser(prog="python -m tests.factory", description=__doc__)
    parser.add_argument("--pages", action="store_true", help="only the pages")
    parser.add_argument("--files", action="store_true", help="only the files")
    parser.add_argument("--big", type=int, default=files.BIG_ROWS, help="rows of the large file")
    parser.add_argument("--out", type=Path, default=None, help="directory for the JSON details")
    args = parser.parse_args(argv)
    both = not (args.pages or args.files)
    with tempfile.TemporaryDirectory(prefix="scrapewatch-factory-") as tmp:
        work = Path(tmp)
        if both or args.pages:
            page_results = score.run_pages(pages.all_cases(), work)
            sys.stdout.write("## Pages\n\n" + score.page_tables(page_results) + "\n\n")
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / "pages.json").write_text(
                    json.dumps(score.page_details(page_results), indent=1, ensure_ascii=False),
                    encoding="utf-8",
                )
        if both or args.files:
            file_results = score.run_files(files.all_cases(), work, big=args.big)
            sys.stdout.write("## Files\n\n" + score.file_tables(file_results) + "\n")
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / "files.json").write_text(
                    json.dumps(score.file_details(file_results), indent=1, ensure_ascii=False),
                    encoding="utf-8",
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
