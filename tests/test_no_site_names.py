"""No public file names a battle site (docs/battle.md, "Public and private").

The URL check runs everywhere. The vault check runs where the private vault is checked out
(a maintainer's clone, and the weekly workflow before it commits anything); a failure names
the file and line, never the host.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from battle import leaks
from battle.vault import have_vault


def test_every_url_in_a_public_file_is_a_practice_site_or_a_service() -> None:
    found = [(f, n) for f, n, kind in leaks.findings(leaks.public_files(), set()) if kind == "url"]
    assert not found, [f"{f.relative_to(leaks.ROOT)}:{n}" for f, n in found]


@pytest.mark.skipif(not have_vault(), reason="the battle vault is not checked out")
def test_no_host_from_the_vault_appears_in_a_public_file() -> None:
    private = leaks.vault_hosts()
    assert len(private) > 100  # the list was read
    found = leaks.findings(leaks.public_files(), private)
    assert not found, [f"{f.relative_to(leaks.ROOT)}:{n}: {k}" for f, n, k in found]


def test_the_check_finds_a_vault_host_and_a_foreign_url(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "sites.yaml").write_text(
        "sites:\n- host: www.shop-one.com\n- host: books.toscrape.com\n"
        "skipped:\n- host: news-two.org\n",
        "utf-8",
    )
    (vault / "private-hosts.txt").write_text("store-three.net\n", "utf-8")
    private = leaks.vault_hosts(vault)
    assert private == {"www.shop-one.com", "shop-one.com", "news-two.org", "store-three.net"}
    doc = tmp_path / "doc.md"
    scheme = "https" + "://"  # kept apart, so this file holds no such URL itself
    doc.write_text(
        "fine: https://books.toscrape.com/ and https://github.com/x and https://a.example/\n"
        "named bare: shop-one.com was read\n"
        "a sub-host is only a URL finding: cdn.news-two.org\n"
        "and with www: www.news-two.org\n"
        f"a URL: {scheme}unlisted-site.io/page\n"
        "a cousin is fine: notshop-one.community\n",
        "utf-8",
    )
    got = [(n, k) for _, n, k in leaks.findings([doc], private)]
    assert got == [(2, "vault host"), (4, "vault host"), (5, "url")]


def _git(cwd: Path, *args: str) -> None:
    import subprocess

    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def test_the_history_check_finds_a_host_the_tree_no_longer_holds(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "runs" / "pw-www.shop-one.com-0").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "runs" / "pw-www.shop-one.com-0" / "r.json").write_text('{"ok": 1}', "utf-8")
    (repo / "notes.md").write_text("read shop-one.com today\n", "utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "first")
    _git(repo, "rm", "-q", "-r", "runs")
    (repo / "notes.md").write_text("read a store today\n", "utf-8")
    _git(repo, "commit", "-q", "-am", "second")
    private = {"www.shop-one.com", "shop-one.com"}
    assert leaks.findings([repo / "notes.md"], private) == []  # the tree is clean
    got = leaks.history_findings(repo, private)
    assert ("notes.md", "host in a version", 1) in got
    assert ("runs/<site>/r.json", "host in the path", 1) in got
    assert all("shop-one" not in where for where, _, _ in got)  # never printed


def test_replacements_map_stores_to_public_names_and_other_hosts_out(tmp_path: Path) -> None:
    import re

    vault = tmp_path / "vault"
    (vault / "benchmarks").mkdir(parents=True)
    (vault / "sites.yaml").write_text("sites:\n- host: news-two.org\n", "utf-8")
    (vault / "private-hosts.txt").write_text("www.store-three.net\n", "utf-8")
    (vault / "benchmarks" / "names.txt").write_text(
        "shopify-store-a.invalid www.store-three.net\n", "utf-8"
    )
    lines = leaks.replacements(vault)
    assert len(lines) == 2
    scheme = "https" + "://"  # kept apart, so this file holds no such URL itself
    text = (
        f"see {scheme}www.store-three.net/x, pw-store-three.net-0, news-two.org; cdn.news-two.org"
    )
    for line in lines:
        pattern, _, repl = line.removeprefix("regex:").partition("==>")
        text = re.sub(pattern, repl, text)
    assert text == (
        f"see {scheme}shopify-store-a.invalid/x, pw-shopify-store-a.invalid-0, site.invalid; "
        "cdn.news-two.org"
    )
