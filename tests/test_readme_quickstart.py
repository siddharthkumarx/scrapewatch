"""The README's quick start runs as it is written, without the network.

The Python block is taken from README.md and executed; httpx gets a transport that answers
from memory with a hand-written page in the markup the block's parser reads. Then the shell
block's command is run on the file the Python block wrote.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from scrapewatch.cli.main import main

httpx = pytest.importorskip("httpx")

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text("utf-8")
QUICK = README[README.index("## Quick start") : README.index("## What a real run looks like")]


def _block(language: str) -> str:
    found = re.search(rf"```{language}\n(.*?)```", QUICK, re.S)
    assert found, language
    return found.group(1)


def _page(number: int) -> str:
    items = "".join(
        f'<li><article class="product_pod"><h3><a href="book-{number}-{i}/index.html" '
        f'title="Book {number}-{i} &amp; friends">Book {number}-{i}</a></h3>'
        f'<div class="product_price"><p class="price_color">£{10 + i}.99</p>'
        f'<p class="instock availability">In stock</p></div></article></li>'
        for i in range(20)
    )
    return (
        "<!doctype html><html><head><title>All products | Books</title></head><body>"
        f"<h1>All products</h1><p>{'Twenty books a page, sorted by title. ' * 12}</p>"
        f"<ol>{items}</ol></body></html>"
    )


def _serve(monkeypatch: pytest.MonkeyPatch, *, fail_page: int | None = None) -> list[str]:
    asked: list[str] = []

    def answer(request: Any) -> Any:
        asked.append(str(request.url))
        number = int(re.search(r"page-(\d+)", str(request.url)).group(1))  # type: ignore[union-attr]
        if number == fail_page:
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=_page(number))

    real = httpx.Client

    def client(**kw: Any) -> Any:
        return real(transport=httpx.MockTransport(answer), **kw)

    monkeypatch.setattr(httpx, "Client", client)
    return asked


def test_the_quick_start_runs_as_written(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("rules.yml").write_text(_block("yaml"), encoding="utf-8")
    asked = _serve(monkeypatch)
    exec(compile(_block("python"), "README quick start", "exec"), {"__name__": "__main__"})
    printed = capsys.readouterr().out.split()
    assert printed[0] == "pass"
    assert Path(printed[1]).is_file()
    assert len(asked) == 5
    lines = Path("books.jsonl").read_text("utf-8").splitlines()
    assert len(lines) == 100

    command = _block("bash").splitlines()[0].split()
    assert command[:2] == ["scrapewatch", "check"]
    got = CliRunner().invoke(main, command[1:], catch_exceptions=False)
    assert got.exit_code == 0, got.output
    assert Path("data/books.jsonl").read_text("utf-8").splitlines() == lines


def test_a_request_that_times_out_is_part_of_the_quick_start_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("rules.yml").write_text(_block("yaml"), encoding="utf-8")
    _serve(monkeypatch, fail_page=3)
    exec(compile(_block("python"), "README quick start", "exec"), {"__name__": "__main__"})
    printed = capsys.readouterr().out.split()
    assert printed[0] != "pass"  # one page in five never answered, and the run knows
    assert len(Path("books.jsonl").read_text("utf-8").splitlines()) == 80
