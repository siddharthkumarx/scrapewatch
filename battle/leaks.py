"""Fail when a public file names a battle site (docs/battle.md, "Public and private").

    python -m battle.leaks          # exit 1 on a finding; prints file:line only

Two checks over every file this repository tracks or is about to commit (``git ls-files
--cached --others --exclude-standard``):

1. Every URL names a practice site (``PRACTICE_HOSTS``), a service the project itself uses
   (``SERVICE_HOSTS``), a host scrapewatch's own code names as a signal (``SIGNAL_HOSTS``)
   or a reserved name (``.example``, ``.test``, ``.invalid``, ``localhost``, example.com).
2. Where the private vault is checked out (battle/vault.py), no host from its site list, its
   skipped sites, its candidates or its ``private-hosts.txt`` appears anywhere as a host
   name, with or without ``www.``, practice sites excepted. A host that only contains one
   of them (``cdn.<platform>.com`` when the platform's own site is a candidate) is not a
   finding; a URL to it still is, by check 1.

A finding prints the file and line, never the host it matched: the log of a public
repository's workflow is public too.
"""

from __future__ import annotations

import ipaddress
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

import yaml

from battle import vault

ROOT = vault.ROOT
# Practice and demo sites built to be read by scrapers: these may be named in public.
PRACTICE_HOSTS = frozenset(
    {
        "automationexercise.com",
        "books.toscrape.com",
        "cornerstone-light-demo.mybigcommerce.com",
        "ecommerce-playground.lambdatest.io",
        "next.medusajs.com",
        "practice.expandtesting.com",
        "pythonscraping.com",
        "quotes.toscrape.com",
        "sandbox.oxylabs.io",
        "scrapeme.live",
        "testpages.eviltester.com",
        "theme-colorblock-demo.myshopify.com",
        "theme-craft-demo.myshopify.com",
        "theme-crave-demo.myshopify.com",
        "theme-dawn-demo.myshopify.com",
        "theme-publisher-demo.myshopify.com",
        "theme-refresh-demo.myshopify.com",
        "theme-ride-demo.myshopify.com",
        "theme-sense-demo.myshopify.com",
        "theme-spotlight-demo.myshopify.com",
        "theme-studio-demo.myshopify.com",
        "theme-taste-demo.myshopify.com",
        "theme-trade-demo.myshopify.com",
        "warehouse-theme-metal.myshopify.com",
        "web-scraping.dev",
        "webscraper.io",
        "www.scrapethissite.com",
        "www.scrapingcourse.com",
    }
)
# Services the project uses: code hosting, packages, badges, licences, its own site.
SERVICE_HOSTS = frozenset(
    {
        "api.github.com",
        "api.telegram.org",
        "creativecommons.org",
        "files.pythonhosted.org",
        "fontsource.org",
        "github.com",
        "img.shields.io",
        "json-schema.org",
        "pypi.org",
        "raw.githubusercontent.com",
        "scripts.sil.org",
        "simpleicons.org",
        "steadydata.co",
        "www.contributor-covenant.org",
        "www.w3.org",
    }
)
# Third-party script and CDN hosts that scrapewatch's own rules name (tracker list, platform
# signatures); tests use them as inputs. Not sites the battle reads.
SIGNAL_HOSTS = frozenset({"static.hotjar.com", "cdn11.bigcommerce.com"})
RESERVED = (".example", ".test", ".invalid", ".localhost")
RESERVED_HOSTS = frozenset({"localhost", "example.com", "example.org", "example.net"})

URL = re.compile(r"\bhttps?://(?:[^\s/@\"'<>]*@)?([^\s/:?#@\"'<>()\[\]{}|\\^`,;*]+)")
NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
SKIP_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".otf")


def public_files(root: Path = ROOT) -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode()
    return [root / f for f in out.split("\0") if f and not f.lower().endswith(SKIP_SUFFIXES)]


def allowed_url_host(host: str) -> bool:
    h = host.lower().rstrip(".")
    if "." not in h or "{" in host:  # one label ("https://a/x") or a template: no real site
        return True
    if h in PRACTICE_HOSTS or h in SERVICE_HOSTS or h in SIGNAL_HOSTS or h in RESERVED_HOSTS:
        return True
    if h.endswith(RESERVED) or h.endswith(tuple("." + r for r in RESERVED_HOSTS)):
        return True
    try:
        ipaddress.ip_address(h)
    except ValueError:
        return False
    return True


def vault_hosts(folder: Path | None = None) -> set[str]:
    """Every host the vault knows (sites, skipped, candidates, private-hosts.txt), bare."""
    d = folder or vault.vault_dir()
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            h = node.get("host")
            if isinstance(h, str) and node.get("category") != "practice":
                found.add(h)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for name in ("sites.yaml", "candidates.yaml"):
        p = d / name
        if p.is_file():
            walk(yaml.safe_load(p.read_text("utf-8")))
    extra = d / "private-hosts.txt"
    if extra.is_file():
        found |= {ln.strip() for ln in extra.read_text("utf-8").splitlines() if ln.strip()}
    out = set()
    for h in found:
        h = h.lower().strip().rstrip(".")
        if not h:
            continue
        out.add(h)
        if h.startswith("www."):
            out.add(h[4:])
    return {h for h in out if not _practice(h)}


def _practice(host: str) -> bool:
    """A practice host, or a parent domain of one (``toscrape.com`` of ``books.toscrape.com``)."""
    bare = host.removeprefix("www.")
    return any(p in (host, bare) or p.endswith("." + bare) for p in PRACTICE_HOSTS)


def findings(files: Iterable[Path], private: set[str]) -> list[tuple[Path, int, str]]:
    """(file, line, kind) for every URL to a site not allowed and every vault host named."""
    out: list[tuple[Path, int, str]] = []
    for f in files:
        try:
            text = f.read_text("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if any(not allowed_url_host(m.group(1)) for m in URL.finditer(line)):
                out.append((f, n, "url"))
            if private:
                low = line.lower()
                if any(
                    t.removeprefix("www.") in private or t in private for t in NAME.findall(low)
                ):
                    out.append((f, n, "vault host"))
    return out


def main() -> int:
    private = vault_hosts() if vault.have_vault() else set()
    found = findings(public_files(), private)
    for f, n, kind in found:
        print(f"{f.relative_to(ROOT)}:{n}: {kind}")
    checked = "with" if private else "without"
    print(f"{len(found)} finding(s), {checked} the vault's host list ({len(private)} hosts)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
