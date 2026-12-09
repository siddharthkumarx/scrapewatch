"""Build the vault's sites.yaml from its candidates.yaml (run by hand, re-run to refresh).

For every candidate: robots.txt, the home page (platform for stores), the Terms page (the
fail-closed screen in battle/terms.py, unless a dated reading is given), the listing page and,
for sites without a known item pattern, page 2 of the listing to learn one. At most 7
requests per host, one every 2 seconds, with the battle's user agent. Nothing read is stored
except the result fields.

    python -m battle.build_sites [--only HOST ...] [--concurrency 16] [--verbose]

Both files are private (battle/vault.py). The output prints counts; ``--verbose`` adds one
line per host, for a maintainer's own terminal only, never a public log.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import yaml

from battle import platforms, terms, vault
from battle.edge import bot_defence
from battle.polite import HostPace, Robots, forbidden_host, new_client
from battle.sites import (
    CATEGORIES,
    PRIVATE_PATH,
    STORE_CATEGORIES,
    TIERS,
    Site,
    SiteList,
)
from battle.text import (
    count_items,
    item_ids,
    learn_shape,
    links,
    max_page,
    page_template,
    same_site_paths,
    total_pages,
    visible_text,
)

MIN_ITEMS = 3
VERBOSE = False


def say(msg: str) -> None:
    """A per-host line, printed only with --verbose (never in a public log)."""
    if VERBOSE:
        print(msg, flush=True)


SOFT_404_NAME = "sw-battle-no-such-page"
# The survey asks the shared Shopify edge at most once a second across stores (each store
# still at most once every 2 seconds); the weekly run keeps the 2-second gap across them.
SHOPIFY_SURVEY_GAP_S = 1.0
SCREEN = "battle terms screen (battle/terms.py)"
ROBOTS_SOURCE = "robots.txt read for scrapewatch-battle (a missing file allows all)"
REFUSED_AT_HOME = frozenset({401, 403, 429, 503})


class Survey:
    def __init__(
        self, client: httpx.AsyncClient, today: date, hints: dict[str, dict[str, Any]] | None = None
    ) -> None:
        self.hints = hints or {}  # host: the past_end of the last list (no new probing)
        self.client = client
        self.pace = HostPace()
        self.robots = Robots(client, self.pace)
        self.today = today

    async def get(self, url: str) -> tuple[httpx.Response | None, str]:
        """One polite GET, after robots.txt; ``(response or None, why not)``."""
        ans = await self.robots.check(url)
        if not ans.allowed:
            return None, f"robots: {ans.source} disallows {urlsplit(url).path or '/'}"
        host = (urlsplit(url).hostname or "").lower()
        async with self.pace.lock(host):
            await self.pace.wait(host)
            try:
                r = await self.client.get(url)
                await r.aread()
            except httpx.HTTPError as exc:
                return None, f"no answer ({type(exc).__name__})"
            finally:
                self.pace.done(host)
        return r, ""

    def skip(self, c: dict[str, Any], reason: str) -> dict[str, Any]:
        return {
            "host": c["host"],
            "category": c["category"],
            "reason": reason,
            "checked": self.today.isoformat(),
        }

    async def terms_for(self, home: httpx.Response, host: str) -> dict[str, Any]:
        base = str(home.url)
        found: list[str] = []
        for url, text in links(home.text, base):
            parts = urlsplit(url)
            if parts.hostname != host:
                continue
            if terms.TERMS_LINK_TEXT.search(text) or terms.TERMS_HREF.search(parts.path):
                if "privacy" in parts.path.lower() or parts.path in found:
                    continue
                found.append(parts.path)
        tries = (found + [p for p in terms.COMMON_TERMS_PATHS if p not in found])[:2]
        for path in tries:
            r, _why = await self.get(f"https://{host}{path}")
            if r is None or r.status_code >= 400:
                continue
            result, word = terms.screen(r.text)
            if result != "none_found":
                return {
                    "result": result,
                    "checked": self.today.isoformat(),
                    "page": urlsplit(str(r.url)).path,
                    "word": word,
                    "by": SCREEN,
                }
        return {
            "result": "none_found",
            "checked": self.today.isoformat(),
            "page": None,
            "word": None,
            "by": SCREEN,
        }

    async def listing_for(
        self, c: dict[str, Any], host: str, home: httpx.Response, platform: str | None
    ) -> tuple[dict[str, Any] | None, str]:
        """Listing path, item spec and past-end plan, or None with the reason.

        A store's listing is its platform's default or a category from its menu; any other
        site uses the candidate's listing, or its home page. The item pattern comes from the
        platform, the candidate, ``<article>`` elements, or the link shape the listing repeats
        (compared with page 2 when the listing has pages). The page template comes from the
        candidate, the platform, or the listing's own links to page 2 and on.
        """
        tries: list[str]
        if c.get("listing"):
            tries = [c["listing"]]
            if platform is None and c["listing"] != c.get("home", "/"):
                tries.append(c.get("home", "/"))  # a listing path that moved: try the home page
        elif platform is not None:
            plat = platforms.PLATFORMS[platform]
            tries = [plat.listing] if plat.listing else []
            tries += platforms.category_candidates(home.text, str(home.url), platform)
            tries = tries[:2]
        else:
            tries = [c.get("home", "/")]
        last_reason = "no listing tried"
        for listing in tries:
            if PRIVATE_PATH.search(listing):
                continue
            url = f"https://{host}{listing}"
            if listing == c.get("home", "/"):
                r: httpx.Response | None = home
            else:
                r, why = await self.get(url)
                if r is None:
                    last_reason = why
                    continue
            assert r is not None
            if r.status_code >= 400 or urlsplit(str(r.url)).hostname != host:
                last_reason = f"listing {listing} http {r.status_code}"
                continue
            q = urlsplit(str(r.url)).query
            listing = urlsplit(str(r.url)).path + (f"?{q}" if q else "")
            body = r.text
            paths = same_site_paths(body, str(r.url))
            template: str | None = c.get("template")
            if template is None and platform is not None:
                suffix = platforms.PLATFORMS[platform].template_suffix
                sep = "" if suffix.startswith("?") or listing.endswith("/") else "/"
                if suffix.startswith("?") and "?" in listing:
                    suffix = "&" + suffix[1:]
                template = listing + sep + suffix
            if template is None and "missing" not in c:
                template = page_template(paths, listing)
            items = c.get("items") or (platforms.PLATFORMS[platform].items if platform else None)
            if items is None:
                items, why = await self.learn_items(host, body, str(r.url), template)
                if items is None:
                    last_reason = why
                    continue
            # Menus link products on every page of a store: past the end, leave out the items
            # the home page also shows. The listing itself is judged on its raw count.
            chrome = item_ids(home.text, str(home.url), items) if listing != "/" else set()
            n = count_items(body, str(r.url), items)
            if n < MIN_ITEMS:
                last_reason = f"listing {listing} shows {n} items"
                continue
            past: dict[str, Any] | None = None
            if template is not None:
                known = self.hints.get(host) or {}
                if known.get("template") == template and known.get("hint"):
                    hint = int(known["hint"])  # probed when the list was last built
                else:
                    last = total_pages(body) or max_page(paths, template) or 1
                    hint = await self.first_empty(host, template, items, last, chrome)
                past = {"template": template, "hint": hint}
            return {"listing": listing, "items": items, "past_end": past, "_n": n}, ""
        return None, last_reason

    async def page_items(
        self, host: str, template: str, items: str, n: int, chrome: set[str]
    ) -> int | None:
        """Items on page n (0 for an error status), None when it could not be read."""
        r, _why = await self.get(f"https://{host}{template.replace('{n}', str(n))}")
        if r is None:
            return None
        if r.status_code >= 400:
            return 0
        return count_items(r.text, str(r.url), items, chrome)

    async def first_empty(
        self, host: str, template: str, items: str, last: int, chrome: set[str]
    ) -> int:
        """The first page past the end: probe up from the last page the listing names.

        At most 6 reads: page last+1, then doubling while pages still have items, then a
        short bisection. Returns the smallest page found empty (or last+1 when unknown).
        """
        lo, budget = last, 6  # lo: highest page known to have items
        hi: int | None = None
        probe = last + 1
        while budget and hi is None:
            n = await self.page_items(host, template, items, probe, chrome)
            budget -= 1
            if n is None:
                return last + 1
            if n == 0:
                hi = probe
            else:
                lo, probe = probe, probe * 4
        if hi is None:
            return probe
        while budget and hi - lo > 1:
            mid = (lo + hi) // 2
            n = await self.page_items(host, template, items, mid, chrome)
            budget -= 1
            if n is None:
                break
            lo, hi = (mid, hi) if n else (lo, mid)
        return hi

    async def learn_items(
        self, host: str, body: str, url: str, template: str | None
    ) -> tuple[str | None, str]:
        """An item pattern: ``<article>`` elements, else the links that differ between page 1
        and page 2, else (no pages) the link shape the page repeats most."""
        if len(re.findall(r"<article\b", body, re.I)) >= MIN_ITEMS:
            return r"<article\b", ""
        p1 = {p for p in same_site_paths(body, url) if "?" not in p}
        if template is None:
            shape = learn_shape(p1, 2 * MIN_ITEMS)
            return (shape, "") if shape else (None, "no item pattern on the listing")
        r2, why = await self.get(f"https://{host}{template.replace('{n}', '2')}")
        if r2 is None or r2.status_code >= 400:
            return None, f"page 2: {why or r2.status_code if r2 else why}"
        p2 = {p for p in same_site_paths(r2.text, str(r2.url)) if "?" not in p}
        shape = learn_shape(p1 ^ p2, 2 * MIN_ITEMS)
        if shape is None:
            return None, "no item pattern between page 1 and page 2"
        return shape, ""

    async def refused_site(
        self, c: dict[str, Any], host: str, status: int, vendor: str | None
    ) -> tuple[str, dict[str, Any]]:
        """A site that refused the survey's home read: kept with the candidate's plan.

        These are the refusals the catch rate needs. The Terms are tried on the common paths;
        when those are refused too, the check says so. The weekly run reads the home page
        (two reads), and stops there while it is refused.
        """
        found = None
        for path in terms.COMMON_TERMS_PATHS[1:3]:
            r, _why = await self.get(f"https://{host}{path}")
            if r is not None and r.status_code < 400:
                result, word = terms.screen(r.text)
                if result != "none_found":
                    found = {
                        "result": result,
                        "checked": self.today.isoformat(),
                        "page": urlsplit(str(r.url)).path,
                        "word": word,
                        "by": SCREEN,
                    }
                    break
        if found is None:
            found = {
                "result": "none_found",
                "checked": self.today.isoformat(),
                "page": None,
                "word": None,
                "by": SCREEN,
                "note": f"home and Terms paths refused the survey (http {status})",
            }
        if found["result"] == "ban":
            return "skipped", self.skip(c, f"Terms name automated access ({found['word']})")
        if c["category"] == "store":
            return "skipped", self.skip(c, f"home http {status}, store platform unknown")
        cat = category_of(c)
        plat = platforms.PLATFORMS.get(cat)
        listing = c.get("listing") or (plat.listing if plat else None) or c.get("home", "/")
        template = c.get("template") or (listing + plat.template_suffix if plat else None)
        past = {"template": template, "hint": 2} if template else None
        items = c.get("items") or (plat.items if plat else r"<article\b")
        site = {
            "host": host,
            "tier": "platform" if cat in STORE_CATEGORIES else "protected",
            "category": cat,
            "kind": c.get("kind", cat),
            "home": c.get("home", "/"),
            "listing": listing,
            "items": items,
            "past_end": past,
            "soft_404": c.get("missing") or soft_404_path(listing),
            "robots": {"allowed": True, "source": ROBOTS_SOURCE, "checked": self.today.isoformat()},
            "terms": found,
            "edge": vendor,
            "framework": None,
            "survey": f"home {status}",
        }
        say(f"ok (refused {status}) {host} {cat}")
        return "site", site

    async def survey(self, c: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        host = c["host"].lower()
        if forbidden_host(host):
            return "skipped", self.skip(c, "never-read list")
        home, why = await self.get(f"https://{host}{c.get('home', '/')}")
        if home is None:
            return "skipped", self.skip(c, f"home: {why}")
        vendor = bot_defence(home.headers, cookie_names(home))
        if home.status_code in REFUSED_AT_HOME and c["category"] != "practice":
            return await self.refused_site(c, host, home.status_code, vendor)
        if home.status_code >= 400:
            return "skipped", self.skip(c, f"home http {home.status_code}")
        final_host = (home.url.host or host).lower()
        if final_host != host:
            if forbidden_host(final_host) or not final_host.endswith(host.removeprefix("www.")):
                return "skipped", self.skip(c, f"home moves to another host {final_host}")
            host = final_host
        category = category_of(c)
        platform = platforms.detect(home.text, dict(home.headers))
        if c["category"] == "store" and platform is None:
            return "skipped", self.skip(c, "store platform not recognised")
        if category in STORE_CATEGORIES:
            platform = category
        elif c["category"] in ("store", "retail") and platform is not None:
            category = platform
        else:
            platform = None if category != "practice" else platform
        fw = platforms.framework(home.text, len(visible_text(home.text)))
        terms_check = c.get("terms") or await self.terms_for(home, host)
        if terms_check["result"] == "ban":
            word = terms_check.get("word")
            return "skipped", self.skip(c, f"Terms name automated access ({word})")
        plan, why = await self.listing_for(c, host, home, platform)
        if plan is None:
            return "skipped", self.skip(c, why)
        site = {
            "host": host,
            "tier": tier_of(category, vendor, fw),
            "category": category,
            "kind": c.get("kind", category),
            "home": c.get("home", "/"),
            "listing": plan["listing"],
            "items": plan["items"],
            "past_end": plan["past_end"],
            "soft_404": c.get("missing") or soft_404_path(plan["listing"]),
            "robots": {"allowed": True, "source": ROBOTS_SOURCE, "checked": self.today.isoformat()},
            "terms": terms_check,
            "edge": vendor,
            "framework": fw,
        }
        say(f"ok {host} {site['tier']} {category} items={plan['_n']} {plan['past_end']}")
        return "site", site


def cookie_names(r: httpx.Response) -> list[str]:
    """Names of the cookies a response sets (never their values)."""
    return [v.split("=", 1)[0].strip() for v in r.headers.get_list("set-cookie")]


def category_of(c: dict[str, Any]) -> str:
    cat = str(c["category"])
    if cat == "store":
        return "retail"
    if cat not in CATEGORIES:
        raise ValueError(f"{c['host']}: unknown category {cat!r}")
    return cat


def tier_of(category: str, vendor: str | None, fw: str | None) -> str:
    """The difficulty tier: practice, platform, protected, js, public (first match)."""
    if category == "practice":
        return "practice"
    if category in STORE_CATEGORIES:
        return "platform"
    if vendor is not None:
        return "protected"
    if fw is not None:
        return "js"
    return "public"


def soft_404_path(listing: str) -> str:
    """A path that does not exist, next to the listing (the soft-404 page)."""
    path = listing.split("?", 1)[0]
    folder = path if path.endswith("/") else path.rsplit("/", 1)[0] + "/"
    out = f"{folder}{SOFT_404_NAME}"
    return out if not PRIVATE_PATH.search(out) else f"/{SOFT_404_NAME}"


async def main_async(args: argparse.Namespace) -> int:
    cands: list[dict[str, Any]] = yaml.safe_load(Path(args.candidates).read_text("utf-8"))[
        "candidates"
    ]
    if args.only:
        cands = [c for c in cands if c["host"] in args.only]
    today = datetime.now(tz=timezone.utc).date()
    sem = asyncio.Semaphore(args.concurrency)
    hints: dict[str, dict[str, Any]] = {}
    if vault.sites_file().exists():
        for old in yaml.safe_load(vault.sites_file().read_text("utf-8")).get("sites", []):
            if isinstance(old.get("past_end"), dict) and old["past_end"].get("template"):
                hints[old["host"]] = old["past_end"]
    async with new_client() as client:
        sv = Survey(client, today, hints)
        for c in cands:  # Shopify stores share one edge: pace them as one host
            if (
                c.get("platform_guess") == "shopify"
                or c["category"] == "shopify"
                or c["host"].endswith(".myshopify.com")
            ):
                sv.pace.share(c["host"].lower(), "platform:shopify", SHOPIFY_SURVEY_GAP_S)

        # Stores on a shared edge wait for one another: give them their own few slots, so
        # they never hold every slot of the survey while they wait.
        shared_sem = asyncio.Semaphore(4)

        # Each result is appended to the checkpoint as it lands; a survey that stops is
        # started again with the same checkpoint and skips the hosts already done.
        ckpt = Path(args.checkpoint) if args.checkpoint else None
        done: dict[str, tuple[str, dict[str, Any]]] = {}
        if ckpt is not None and ckpt.exists():
            for line in ckpt.read_text("utf-8").splitlines():
                kind, rec, cand_host = json.loads(line)
                done[cand_host] = (kind, rec)

        async def one(c: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            if c["host"] in done:
                return done[c["host"]]
            shared = sv.pace.key(c["host"].lower()) != c["host"].lower()
            async with shared_sem if shared else sem:
                try:
                    res = await sv.survey(c)
                except Exception as exc:  # one odd site never stops the survey
                    res = "skipped", sv.skip(c, f"survey error {type(exc).__name__}")
            if res[0] == "site":
                try:
                    Site.model_validate(res[1])
                except ValueError as exc:  # a plan the hard rules refuse is a skip
                    why = str(exc).split("\n")[1].strip()[:160] if "\n" in str(exc) else "invalid"
                    res = "skipped", sv.skip(c, f"plan refused: {why}")
            if ckpt is not None:
                with ckpt.open("a", encoding="utf-8") as f:
                    f.write(json.dumps([res[0], res[1], c["host"]], default=str) + "\n")
            return res

        results = await asyncio.gather(*(one(c) for c in cands))
    sites = [r for kind, r in results if kind == "site"]
    skipped = [r for kind, r in results if kind == "skipped"]
    for s in skipped:
        say(f"skip {s['host']}: {s['reason']}")
    out = Path(args.out)
    if args.only and out.exists():
        old = yaml.safe_load(out.read_text("utf-8"))
        keep = {c["host"].lower() for c in cands} | {s["host"] for s in sites}
        sites = [s for s in old["sites"] if s["host"] not in keep] + sites
        skipped = [s for s in old.get("skipped", []) if s["host"] not in keep] + skipped
    unique: dict[str, dict[str, Any]] = {}
    for s in sites:
        unique.setdefault(s["host"], s)
    sites = list(unique.values())
    tiers = {t: i for i, t in enumerate(TIERS)}
    cats = {c: i for i, c in enumerate(CATEGORIES)}
    sites.sort(key=lambda s: (tiers[s["tier"]], cats[s["category"]], s["host"]))
    skipped.sort(key=lambda s: (s["category"], s["host"]))
    doc = {"version": 1, "built": today.isoformat(), "sites": sites, "skipped": skipped}
    SiteList.model_validate(doc)
    header = (
        "# Sites the weekly battle reads (docs/battle.md), from `python -m battle.build_sites`\n"
        "# from candidates.yaml: robots.txt and Terms checked on the date given per site.\n"
        "# Sites whose Terms name automated access, or that the survey could not use, are under\n"
        "# `skipped` with the reason. Private: public files hold aggregates only.\n"
        "# Tiers: practice, platform (store platforms), js (JavaScript-heavy), public (data\n"
        "# sources and publishers), protected (a bot-defence signal on the home page).\n"
    )
    out.write_text(header + yaml.safe_dump(doc, sort_keys=False, width=110), "utf-8")
    print(f"{len(sites)} sites, {len(skipped)} skipped", file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--candidates", default=str(vault.candidates_file()))
    ap.add_argument("--out", default=str(vault.sites_file()))
    ap.add_argument("--checkpoint", default=None, help="JSON lines of results, to resume")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--verbose", action="store_true", help="one line per host (local only)")
    args = ap.parse_args()
    global VERBOSE
    VERBOSE = args.verbose
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
