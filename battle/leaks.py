"""Fail when a public file names a battle site (docs/battle.md, "Public and private").

    python -m battle.leaks            # exit 1 on a finding; prints file:line only
    python -m battle.leaks --history  # every version in the git history (vault needed)
    python -m battle.leaks --replacements FILE  # git filter-repo --replace-text input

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

``--history`` runs check 2 on the whole git history instead of the working tree: every
blob reachable from any branch or tag, every path name and every commit and tag message.
It needs the vault (it fails closed without it) and is how a maintainer checks that a
history rewrite (docs/maintainers-leak-cleanup.md) removed every host. It prints the path
with any segment that names a host masked as ``<site>``, and the number of versions.

``--replacements FILE`` writes the input of ``git filter-repo --replace-text`` for that
rewrite: the benchmark's three stores become their public names
(``shopify-store-a.invalid`` to ``-c.invalid``, from the vault's ``benchmarks/names.txt``)
and every other vault host becomes ``site.invalid``. FILE must be outside the repository
(it lists every host); only counts are printed.

A finding prints the file and line, never the host it matched: the log of a public
repository's workflow is public too.
"""

from __future__ import annotations

import collections
import ipaddress
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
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
        "support.github.com",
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
TAG_FORMAT = "%(refname:short)%x1f%(contents)%x1e"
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


def _names_a_host(text: str, private: set[str]) -> bool:
    return any(t.removeprefix("www.") in private or t in private for t in NAME.findall(text))


def _segment_hosts(segment: str, private: set[str]) -> bool:
    """True when a path segment names a host, also joined to other words ("pw-<host>-0")."""
    low = segment.lower()
    if _names_a_host(low, private):
        return True
    for host in private:
        i = low.find(host)
        while i >= 0:
            before = low[i - 1] if i else ""
            j = i + len(host)
            after = low[j] if j < len(low) else ""
            www = low[max(0, i - 4) : i] == "www."
            if (www or not (before.isalnum() or before == ".")) and not after.isalnum():
                return True
            i = low.find(host, i + 1)
    return False


def mask_path(path: str, private: set[str]) -> str:
    """The path with every segment that names a vault host replaced by ``<site>``."""
    return "/".join("<site>" if _segment_hosts(s, private) else s for s in path.split("/"))


def _history_blobs(root: Path) -> Iterator[tuple[list[str], bytes]]:
    """(paths, content) of every blob reachable from any ref."""
    listing = subprocess.run(
        ["git", "rev-list", "--objects", "--all"],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8", "replace")
    paths: dict[str, list[str]] = collections.defaultdict(list)
    for line in listing.splitlines():
        sha, _, name = line.partition(" ")
        if name:
            paths[sha].append(name)
    with subprocess.Popen(
        ["git", "cat-file", "--batch"],  # noqa: S607
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:
        if proc.stdin is None or proc.stdout is None:  # pragma: no cover - PIPE was asked
            return
        for sha, names in paths.items():
            proc.stdin.write(sha.encode() + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            size = int(header[2]) if len(header) == 3 else 0
            data = proc.stdout.read(size)
            proc.stdout.read(1)
            if len(header) == 3 and header[1] == b"blob":
                yield names, data


def history_findings(root: Path, private: set[str]) -> list[tuple[str, str, int]]:
    """(masked path or commit, kind, versions) for every host in the git history."""
    found: collections.Counter[tuple[str, str]] = collections.Counter()
    masked: dict[str, str] = {}

    def mask(name: str) -> str:
        if name not in masked:
            masked[name] = mask_path(name, private)
        return masked[name]

    for names, data in _history_blobs(root):
        for name in names:
            if mask(name) != name:
                found[(mask(name), "host in the path")] += 1
        if b"\x00" in data[:8000] or Path(names[0]).suffix.lower() in SKIP_SUFFIXES:
            continue
        if _names_a_host(data.decode("utf-8", "replace").lower(), private):
            for name in names:
                found[(mask(name), "host in a version")] += 1
    log = subprocess.run(
        ["git", "log", "--all", "--format=%H%x1f%B%x1e"],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8", "replace")
    for chunk in log.split("\x1e"):
        sha, _, message = chunk.strip().partition("\x1f")
        if sha and _names_a_host(message.lower(), private):
            found[(sha[:12], "host in a commit message")] += 1
    tags = subprocess.run(  # noqa: S603 - fixed git command
        ["git", "for-each-ref", "refs/tags", f"--format={TAG_FORMAT}"],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8", "replace")
    for chunk in tags.split("\x1e"):
        tag, _, message = chunk.strip().partition("\x1f")
        if tag and _names_a_host(message.lower(), private):
            found[(tag, "host in a tag message")] += 1
    return [(where, kind, n) for (where, kind), n in sorted(found.items())]


def _host_regex(hosts: Iterable[str]) -> str:
    """One case-insensitive regex for the hosts, with or without www., bounded on both sides."""
    bare = sorted({h.removeprefix("www.") for h in hosts}, key=lambda h: (-len(h), h))
    alts = "|".join(re.escape(h) for h in bare)
    return rf"(?i)(?<![a-z0-9.])(?:www\.)?(?:{alts})(?![a-z0-9])"


def replacements(folder: Path) -> list[str]:
    """``git filter-repo --replace-text`` lines: stores to their public names, hosts out."""
    private = vault_hosts(folder)
    lines: list[str] = []
    names = folder / "benchmarks" / "names.txt"
    stores: set[str] = set()
    if names.is_file():
        for row in names.read_text("utf-8").splitlines():
            parts = row.split()
            if len(parts) == 2 and parts[0].endswith(".invalid"):
                public, real = parts
                stores.add(real.lower())
                lines.append(f"regex:{_host_regex([real.lower()])}==>{public}")
    store_names = {s.removeprefix("www.") for s in stores}
    rest = {h for h in private if h.removeprefix("www.") not in store_names}
    if rest:
        lines.append(f"regex:{_host_regex(rest)}==>site.invalid")
    return lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 2 and args[0] == "--replacements":
        out = Path(args[1]).resolve()
        if out.is_relative_to(ROOT):
            print("write the replacements outside the repository", file=sys.stderr)
            return 2
        lines = replacements(vault.require())
        out.write_text("\n".join(lines) + "\n", "utf-8")
        hosts = len(vault_hosts(vault.require()))
        print(f"{len(lines)} replacement line(s) written ({hosts} hosts)")
        return 0
    if args == ["--history"]:
        private = vault_hosts(vault.require())
        hist = history_findings(ROOT, private)
        for where, kind, n in hist:
            print(f"{where}: {kind} ({n} version(s))")
        print(f"{len(hist)} finding(s) in the git history ({len(private)} vault hosts)")
        return 1 if hist else 0
    if args:
        print("usage: python -m battle.leaks [--history | --replacements FILE]", file=sys.stderr)
        return 2
    private = vault_hosts() if vault.have_vault() else set()
    found = findings(public_files(), private)
    for f, n, kind in found:
        print(f"{f.relative_to(ROOT)}:{n}: {kind}")
    checked = "with" if private else "without"
    print(f"{len(found)} finding(s), {checked} the vault's host list ({len(private)} hosts)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
