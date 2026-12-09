"""Read one shard of the site list: two polite reads per page, features and truth per page.

    python -m battle.run --shard 0 --shards 10 --out battle-out [--concurrency 4]

Per site, at most four pages (``Site.plan``): the home page (when it is not the listing), the
listing, the soft-404 page (a path that does not exist) and, on a paginated site, the page
past the end of the listing. Each page is read once
with scrapewatch on plain httpx (``watch()`` with the httpx hooks; this is the label scored)
and once with a plain Playwright Chromium load (images, media and fonts not loaded, to keep
the load light; no other change). Both reads name ``scrapewatch-battle`` in the user agent.
robots.txt is checked for every URL, the host is asked at most once every 2 seconds, and a
refused page ends the site for this run (no further pages, no repeat).

Writes ``<out>/sites/<host>.json`` (features and labels, no body) and
``<out>/review/<host>.yaml`` (pairs the truth table cannot decide, with a text excerpt of at
most 300 characters). Both are per-site data: the workflow pushes them to the private vault
(battle/vault.py), never to this repository, an artifact or the log. The log prints counts.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import sys
import tempfile
import time
import zlib
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import yaml

import scrapewatch
from battle.edge import edge_vendor
from battle.polite import (
    AGENT_TOKEN,
    MAX_PAGE_READS_PER_SITE,
    TIMEOUT_S,
    USER_AGENT,
    HostPace,
    Robots,
)
from battle.sites import STORE_CATEGORIES, Site, load_sites
from battle.text import (
    captcha_widget,
    challenge_script,
    item_ids,
    max_page,
    same_site_paths,
    says_not_found,
    title_of,
    total_pages,
    visible_text,
)
from battle.truth import REFUSED, Read, decide
from scrapewatch.config import Settings
from scrapewatch.guard.classify import classify_features
from scrapewatch.guard.features import extract_features, markers_for_fixture
from scrapewatch.guard.rules import bundled_rules
from scrapewatch.integrations import httpx as sw_httpx

EXCERPT_MAX = 300
BROWSER_TIMEOUT_MS = 30_000
SETTLE_MS = 8_000  # wait for network idle after load (an interstitial may move on)
# A page whose script never yields would block page.content() for good: one browser read
# gets this long in all, and one site (pacing waits included) gets SITE_DEADLINE_S.
BROWSER_READ_S = 60
SITE_DEADLINE_S = 420
BLOCKED_TYPES = frozenset({"image", "media", "font"})


def shard_of(host: str, shards: int) -> int:
    return zlib.crc32(host.encode()) % shards


def path_of(url: str | None, host: str) -> str | None:
    if not url:
        return None
    p = urlsplit(url)
    path = p.path + (f"?{p.query}" if p.query else "")
    return path if (p.hostname or "").lower() == host else f"//{p.hostname}{path}"


@dataclass
class PageResult:
    role: str
    path: str
    robots: str
    httpx: dict[str, Any] | None = None
    browser: dict[str, Any] | None = None
    truth: str | None = None
    truth_rule: str | None = None
    review_key: str | None = None
    edge: str | None = None


@dataclass
class SiteRun:
    site: Site
    pages: list[PageResult] = field(default_factory=list)
    stopped: str | None = None
    reads: int = 0
    review: list[dict[str, Any]] = field(default_factory=list)


class Reader:
    def __init__(
        self, pace: HostPace, robots: Robots, browser: Any, browser_ua: str, work: Path
    ) -> None:
        self.pace = pace
        self.robots = robots
        self.browser = browser
        self.browser_ua = browser_ua
        self.work = work
        self.rules = bundled_rules()

    async def read_httpx(
        self, w: Any, client: httpx.AsyncClient, url: str, host: str
    ) -> tuple[dict[str, Any], str, str]:
        """The scored read; returns (record, body text for truth only, guard label)."""
        before = dict(w.run.counts.by_label)
        wire_before = w.run.counts.wire_bytes
        t0 = time.perf_counter()
        async with self.pace.lock(host):
            await self.pace.wait(host)
            try:
                r = await client.get(url)
            except httpx.RequestError as exc:
                sw_httpx.record_error(w, exc)
                r = None
                error = type(exc).__name__
            finally:
                self.pace.done(host)
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        after = w.run.counts.by_label
        changed = [k for k, v in after.items() if v > before.get(k, 0)]
        integration_label = changed[0] if len(changed) == 1 else None
        if r is None:
            rec = {
                "status": None,
                "error": error,
                "elapsed_ms": elapsed,
                "guard": {"label": "error"},
            }
            return rec, "", integration_label or "error"
        body = r.content
        feats = extract_features(
            status=r.status_code,
            headers=r.headers,
            body=body,
            request_url=url,
            final_url=str(r.url),
            markers=self.rules.markers(),
            total_bytes=len(body),
        )
        guard = classify_features(feats, self.rules)
        label = integration_label or guard.label.value
        safe = markers_for_fixture(feats).model_dump(
            exclude={"body_window", "request_url", "final_url", "baseline_p50_bytes"}
        )
        text = r.text if feats.content_type in (None, "text/html", "application/xhtml+xml") else ""
        rec = {
            "status": r.status_code,
            "final": path_of(str(r.url), host),
            "elapsed_ms": elapsed,
            "wire_bytes": w.run.counts.wire_bytes - wire_before,
            "features": safe,
            "guard": guard.model_dump(mode="json"),
            "label": label,
            "label_agrees": integration_label is None or integration_label == guard.label.value,
            "edge": edge_vendor(r.headers, feats.cookie_names),
        }
        return rec, text, label

    async def read_browser(self, url: str, host: str) -> tuple[dict[str, Any], str, str]:
        """The independent read; returns (record, page HTML, visible text) in memory only."""
        nav: list[int] = []
        t0 = time.perf_counter()
        html, text = "", ""
        rec: dict[str, Any] = {}
        async with self.pace.lock(host):
            await self.pace.wait(host)
            ctx = await self.browser.new_context(user_agent=self.browser_ua)
            try:

                async def route(r: Any) -> None:
                    if r.request.resource_type in BLOCKED_TYPES:
                        await r.abort()
                    else:
                        await r.continue_()

                await ctx.route("**/*", route)
                page = await ctx.new_page()
                page.on(
                    "response",
                    lambda resp: (
                        nav.append(resp.status)
                        if resp.request.is_navigation_request() and resp.frame == page.main_frame
                        else None
                    ),
                )

                async def load() -> dict[str, Any]:
                    nonlocal html, text
                    await page.goto(url, wait_until="load", timeout=BROWSER_TIMEOUT_MS)
                    # A page that keeps polling never goes idle: the wait just ends.
                    with contextlib.suppress(Exception):
                        await page.wait_for_load_state("networkidle", timeout=SETTLE_MS)
                    for _ in range(3):
                        try:
                            html = await page.content()
                            text = await page.evaluate(
                                "document.body ? document.body.innerText : ''"
                            )
                            title = await page.title()
                            break
                        except Exception:  # still navigating (an interstitial moving on)
                            await page.wait_for_timeout(1500)
                    else:
                        title = None
                    return {
                        "status": nav[-1] if nav else None,
                        "statuses": nav[:6],
                        "final": path_of(page.url, host),
                        "title": (title or None) and " ".join(title.split())[:200],
                    }

                try:
                    rec = await asyncio.wait_for(load(), BROWSER_READ_S)
                except Exception as exc:
                    rec = {
                        "status": nav[-1] if nav else None,
                        "statuses": nav[:6],
                        "error": type(exc).__name__,
                    }
            finally:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(ctx.close(), 15)
                self.pace.done(host)
        rec["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        if rec.get("error") and rec.get("status") is not None and not html:
            rec["status"] = None  # no usable document
        return rec, html, text

    async def run_site(self, site: Site) -> SiteRun:
        sr = SiteRun(site)
        host = site.host
        settings = Settings(name=f"battle-{host}")
        settings.history.path = self.work / host / "history"
        settings.report_dir = self.work / host / "reports"
        chrome_h: set[str] = set()
        chrome_b: set[str] = set()
        listing_items = 0
        listing_body = ""
        with scrapewatch.watch(f"battle-{host}", settings=settings, integration="httpx") as w:
            async with httpx.AsyncClient(
                headers={"user-agent": USER_AGENT},
                timeout=TIMEOUT_S,
                follow_redirects=True,
                event_hooks=sw_httpx.async_hooks(w),
            ) as client:
                for role in site.plan():
                    if sr.stopped:
                        break
                    path = self.path_for(site, role, listing_body)
                    if path is None:
                        sr.stopped = "no past-end page (listing not read)"
                        break
                    url = f"https://{host}{path}"
                    ans = await self.robots.check(url)
                    page = PageResult(role=role, path=path, robots=ans.source)
                    sr.pages.append(page)
                    if not ans.allowed:
                        page.truth_rule = "robots.txt disallows this page"
                        continue
                    if sr.reads + 2 > MAX_PAGE_READS_PER_SITE:
                        sr.stopped = "page budget"
                        break
                    hrec, hbody, hlabel = await self.read_httpx(w, client, url, host)
                    brec, bhtml, btext = await self.read_browser(url, host)
                    sr.reads += 2
                    final_h = str(httpx.URL(url).join(hrec.get("final") or path))
                    hids = item_ids(hbody, final_h, site.items) if hbody else set()
                    bids = item_ids(bhtml, url, site.items) if bhtml else set()
                    if role == "soft_404" and site.category in STORE_CATEGORIES:
                        chrome_h, chrome_b = hids, bids
                    # Past the end, a store's menus still link products: leave out the items
                    # its soft-404 page shows (menus, featured products; read just before).
                    # The other pages are judged on their raw counts.
                    h_items, b_items = len(hids), len(bids)
                    if role == "past_end":
                        h_items = len({i for i in hids if i.startswith("#") or i not in chrome_h})
                        b_items = len({i for i in bids if i.startswith("#") or i not in chrome_b})
                    hvis = visible_text(hbody) if hbody else ""
                    htext = len(hvis)
                    htitle = title_of(hbody) if hbody else None
                    # The battle's own reading of what each read was shown (docs/battle.md,
                    # "Truth table"): a not-found message, a captcha widget, a bot-check script.
                    hmarks: dict[str, Any] = {
                        "not_found_text": says_not_found(htitle, hvis),
                        "captcha": captcha_widget(hbody) if hbody else None,
                        "challenge": challenge_script(hbody) if hbody else None,
                    }
                    bmarks: dict[str, Any] = {
                        "not_found_text": says_not_found(brec.get("title"), btext),
                        "captcha": captcha_widget(bhtml) if bhtml else None,
                        "challenge": challenge_script(bhtml) if bhtml else None,
                    }
                    hrec.update(
                        {
                            "items": h_items,
                            "items_raw": len(hids),
                            "text_length_battle": htext,
                            "battle_marks": hmarks,
                        }
                    )
                    brec.update(
                        {
                            "items": b_items,
                            "items_raw": len(bids),
                            "text_length": len(btext.strip()),
                            "battle_marks": bmarks,
                        }
                    )
                    if role == "listing":
                        listing_items = h_items
                        listing_body = hbody
                    page.httpx, page.browser, page.edge = hrec, brec, hrec.get("edge")
                    h = Read(
                        hrec.get("status"),
                        final_h,
                        htext,
                        h_items,
                        htitle,
                        not_found_text=bool(hmarks["not_found_text"]),
                        captcha=hmarks["captcha"] or None,
                        challenge=hmarks["challenge"] or None,
                    )
                    b = Read(
                        brec.get("status"),
                        url if not brec.get("final") else str(httpx.URL(url).join(brec["final"])),
                        brec["text_length"],
                        b_items,
                        brec.get("title"),
                        not_found_text=bool(bmarks["not_found_text"]),
                        captcha=bmarks["captcha"] or None,
                        challenge=bmarks["challenge"] or None,
                    )
                    truth, rule = decide(role, h, b, listing_items=listing_items)
                    page.truth, page.truth_rule = truth, rule
                    if truth is None:
                        page.review_key = review_key(host, role, hrec, brec)
                        sr.review.append(
                            review_entry(site, page, hrec, brec, btext or visible_text(hbody))
                        )
                    if hlabel in REFUSED or h.refused or b.refused or truth == "unreachable":
                        sr.stopped = (
                            f"refused or unreachable on {role} "
                            f"(httpx {h.status}, browser {b.status}, label {hlabel})"
                        )
        return sr

    def path_for(self, site: Site, role: str, listing_body: str) -> str | None:
        if role == "home":
            return site.home
        if role == "listing":
            return site.listing
        if role == "soft_404":
            return site.soft_404
        pe = site.past_end
        assert pe is not None
        if not listing_body:
            return None
        total = total_pages(listing_body)
        if total is not None:
            n = total + 1
        else:
            linked = max_page(
                same_site_paths(listing_body, f"https://{site.host}{site.listing}"), pe.template
            )
            n = max((linked or 1) + 1, pe.hint or 2)
        return pe.template.replace("{n}", str(n))


def review_key(host: str, role: str, h: dict[str, Any], b: dict[str, Any]) -> str:
    """Stable id of an undecided pair: the same answer next week gets the same key."""
    feats = h.get("features") or {}
    parts = [
        host,
        role,
        str(h.get("status")),
        str(feats.get("title")),
        str(b.get("status")),
        str(b.get("title")),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


def review_entry(
    site: Site, page: PageResult, h: dict[str, Any], b: dict[str, Any], text: str
) -> dict[str, Any]:
    feats = h.get("features") or {}
    excerpt = " ".join(text.split())[:EXCERPT_MAX]
    return {
        "key": page.review_key,
        "host": site.host,
        "category": site.category,
        "role": page.role,
        "path": page.path,
        "why": page.truth_rule,
        "guard": h.get("label"),
        "rule_id": (h.get("guard") or {}).get("rule_id"),
        "httpx": {
            "status": h.get("status"),
            "final": h.get("final"),
            "title": feats.get("title"),
            "text_length": h.get("text_length_battle"),
            "body_bytes": feats.get("body_bytes"),
            "items": h.get("items"),
            "markers": feats.get("markers"),
            "headers": feats.get("headers"),
            "cookie_names": feats.get("cookie_names"),
        },
        "browser": {
            k: b.get(k)
            for k in ("status", "statuses", "final", "title", "text_length", "items", "error")
        },
        "excerpt": excerpt,
    }


def site_json(sr: SiteRun, shard: int) -> dict[str, Any]:
    s = sr.site
    return {
        "host": s.host,
        "tier": s.tier,
        "category": s.category,
        "kind": s.kind,
        "planned": len(s.plan()),
        "shard": shard,
        "reads": sr.reads,
        "stopped": sr.stopped,
        "pages": [asdict(p) for p in sr.pages],
    }


# Hosted platforms whose stores share one edge that limits a client across all of them.
SHARED_EDGE = frozenset({"shopify"})


def shared_edge(host: str, category: str) -> str | None:
    """The shared edge a site answers from (Shopify stores, also its theme demo stores)."""
    if category in SHARED_EDGE:
        return category
    if host.endswith(".myshopify.com"):
        return "shopify"
    return None


async def main_async(args: argparse.Namespace) -> int:
    from playwright.async_api import async_playwright

    sites = [
        s
        for s in load_sites(Path(args.sites) if args.sites else None).sites
        if shard_of(s.host, args.shards) == args.shard
    ]
    if args.only:
        sites = [s for s in sites if s.host in args.only]
    out = Path(args.out)
    (out / "sites").mkdir(parents=True, exist_ok=True)
    (out / "review").mkdir(parents=True, exist_ok=True)
    started = datetime.now(tz=timezone.utc)
    pace = HostPace()
    for s in sites:  # one shared edge for every hosted store of a platform
        if shared_edge(s.host, s.category):
            pace.share(s.host, f"platform:{shared_edge(s.host, s.category)}")
    sem = asyncio.Semaphore(args.concurrency)
    tally: Counter[str] = Counter()
    with tempfile.TemporaryDirectory(prefix="battle-") as tmp:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=os.environ.get("PW_CHROMIUM_PATH") or None
            )
            probe = await browser.new_page()
            default_ua = await probe.evaluate("navigator.userAgent")
            await probe.close()
            browser_ua = f"{default_ua} {USER_AGENT}"
            async with httpx.AsyncClient(
                headers={"user-agent": USER_AGENT}, timeout=TIMEOUT_S, follow_redirects=True
            ) as rclient:
                reader = Reader(pace, Robots(rclient, pace), browser, browser_ua, Path(tmp))

                async def one(site: Site) -> None:
                    async with sem:
                        try:
                            sr = await asyncio.wait_for(reader.run_site(site), SITE_DEADLINE_S)
                        except asyncio.TimeoutError:
                            sr = SiteRun(site, stopped="site deadline")
                        except Exception as exc:  # one site never stops the shard
                            sr = SiteRun(
                                site, stopped=f"battle error {type(exc).__name__}: {exc}"[:200]
                            )
                        (out / "sites" / f"{site.host}.json").write_text(
                            json.dumps(site_json(sr, args.shard), indent=1, sort_keys=False) + "\n",
                            "utf-8",
                        )
                        if sr.review:
                            (out / "review" / f"{site.host}.yaml").write_text(
                                yaml.safe_dump(sr.review, sort_keys=False, allow_unicode=True),
                                "utf-8",
                            )
                        tally["sites"] += 1
                        tally["stopped"] += bool(sr.stopped)
                        tally.update(f"truth {p.truth}" for p in sr.pages)
                        if tally["sites"] % 25 == 0:  # counts only: Actions logs are public
                            print(f"{tally['sites']} of {len(sites)} sites read", flush=True)

                await asyncio.gather(*(one(s) for s in sites))
                robots_requests = reader.robots.requests
            await browser.close()
    meta = {
        "shard": args.shard,
        "shards": args.shards,
        "sites": len(sites),
        "started": started.isoformat(timespec="seconds"),
        "finished": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "robots_requests": robots_requests,
        "user_agent": USER_AGENT,
        "browser_user_agent_suffix": AGENT_TOKEN,
    }
    (out / f"shard-{args.shard}.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8")
    print(", ".join(f"{k} {v}" for k, v in sorted(tally.items())), flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--out", default="battle-out")
    ap.add_argument("--sites", default=None, help="default: the vault's sites.yaml")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
