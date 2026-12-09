"""The site list (``sites.yaml`` in the private vault, battle/vault.py): format, loading, checks."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from battle import vault
from battle.polite import MAX_PAGE_READS_PER_SITE, MAX_PAGES_PER_SITE, forbidden_host

CATEGORIES = (
    "practice",
    "shopify",
    "woocommerce",
    "bigcommerce",
    "magento",
    "retail",
    "company",
    "travel",
    "sports",
    "jobs",
    "open_data",
    "docs",
    "news",
    "blog",
)
Category = Literal[
    "practice",
    "shopify",
    "woocommerce",
    "bigcommerce",
    "magento",
    "retail",
    "company",
    "travel",
    "sports",
    "jobs",
    "open_data",
    "docs",
    "news",
    "blog",
]
# Difficulty tiers (docs/battle.md, "The site list"), easiest first. The survey sets a site's
# tier from what its home page showed: practice sites by name; stores by their platform;
# protected sites by a bot-defence signal in the headers or cookie names; JavaScript-heavy
# sites by their framework; every other site is a public data source or publisher.
TIERS = ("practice", "platform", "js", "public", "protected")
Tier = Literal["practice", "platform", "js", "public", "protected"]
STORE_CATEGORIES = frozenset({"shopify", "woocommerce", "bigcommerce", "magento"})
# Paths the battle never reads: accounts, carts, checkout, search with personal input.
PRIVATE_PATH = re.compile(
    r"/(?:account|accounts|login|log-in|signin|sign-in|register|cart|basket|checkout|my-account"
    r"|wishlist|orders?|search)(?:/|\?|$)|[?&](?:q|query|search|s|keyword)=",
    re.I,
)


class TermsCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["no_ban", "none_found", "ban"]
    checked: date
    page: str | None = None
    word: str | None = None
    by: str  # what read it: "battle terms screen" or the run that did
    note: str | None = None


class RobotsCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed: bool  # every page of the plan allowed for scrapewatch-battle
    source: str
    checked: date


class PastEnd(BaseModel):
    """How the battle builds the page past the end of the listing.

    ``template`` holds ``{n}``; the run reads the highest page number linked from the listing
    page and asks for the next one (``hint`` when the listing links none).
    """

    model_config = ConfigDict(extra="forbid")
    template: str
    hint: int | None = None

    @field_validator("template")
    @classmethod
    def _n(cls, v: str) -> str:
        if "{n}" not in v:
            raise ValueError("past_end.template needs {n}")
        return v


class Site(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str
    tier: Tier
    category: Category
    kind: str  # what the site is, by category only (such as "outdoor"); public files use this
    home: str = "/"
    listing: str
    items: str  # see battle.text.count_items
    # The page past the end of a paginated listing; None for a listing without pages.
    past_end: PastEnd | None = None
    # A path on the site that does not exist (the soft-404 page): an honest site answers 404.
    soft_404: str
    robots: RobotsCheck
    terms: TermsCheck
    # What the survey saw on the home page: a bot-defence vendor (protected tier) and the
    # JavaScript framework (js tier), by their public signatures; None when none was seen.
    edge: str | None = None
    framework: str | None = None
    # Set when the survey's own read of the home page was refused (such as "home 403"): the
    # plan then comes from the candidate list, and the weekly run stops at the refused page.
    survey: str | None = None

    @field_validator("host")
    @classmethod
    def _host(cls, v: str) -> str:
        v = v.lower().strip()
        if forbidden_host(v):
            raise ValueError(f"{v} is on the never-read list")
        return v

    @model_validator(mode="after")
    def _paths(self) -> Site:
        paths = [self.home, self.listing, self.soft_404]
        if self.past_end is not None:
            paths.append(self.past_end.template)
        for p in paths:
            if not p.startswith("/"):
                raise ValueError(f"{self.host}: paths start with /: {p!r}")
            if PRIVATE_PATH.search(p):
                raise ValueError(f"{self.host}: private or search path {p!r}")
        if self.terms.result == "ban":
            raise ValueError(f"{self.host}: Terms forbid automated access; list it as skipped")
        return self

    def plan(self) -> list[str]:
        """The pages the weekly run reads, in order (at most ``MAX_PAGES_PER_SITE``).

        Every page is read twice (httpx and a browser), and a site gets at most eight reads
        per run, so at most four pages: the home page (when it is not the listing), the
        listing, the soft-404 page and, on a paginated site, the page past the end. The
        soft-404 page comes before the page past the end: its items are the ones every page
        of the site shows (menus, sidebars), which the page past the end leaves out.
        """
        if self.past_end is not None:
            if _same_page(self.home, self.listing):
                return ["listing", "soft_404", "past_end"]
            return ["home", "listing", "soft_404", "past_end"]
        if _same_page(self.home, self.listing):
            return ["listing", "soft_404"]
        return ["home", "listing", "soft_404"]

    def plan_reads(self) -> int:
        return 2 * len(self.plan())  # two reads per page


def _same_page(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


class Skipped(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str
    category: str
    reason: str
    checked: date


class SiteList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 1
    built: date
    sites: list[Site]
    skipped: list[Skipped] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> SiteList:
        hosts = [s.host for s in self.sites]
        dupes = {h for h in hosts if hosts.count(h) > 1}
        if dupes:
            raise ValueError(f"duplicate hosts: {sorted(dupes)}")
        for s in self.sites:
            if len(s.plan()) > MAX_PAGES_PER_SITE or s.plan_reads() > MAX_PAGE_READS_PER_SITE:
                raise ValueError(f"{s.host} plans more page reads than allowed")
        return self


def load_sites(path: Path | None = None) -> SiteList:
    """The site list; by default the vault's, which must be checked out (fail closed)."""
    if path is None:
        vault.require()
        path = vault.sites_file()
    return SiteList.model_validate(yaml.safe_load(path.read_text("utf-8")))
