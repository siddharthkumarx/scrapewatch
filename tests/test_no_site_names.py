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
