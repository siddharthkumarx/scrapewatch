"""The site list (battle/sites.yaml): its format, loading and checks."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from battle.polite import MAX_PAGE_READS_PER_SITE, forbidden_host

SITES_FILE = Path(__file__).with_name("sites.yaml")
CATEGORIES = (
    "practice",
    "shopify",
    "woocommerce",
    "bigcommerce",
    "magento",
    "jobs",
    "open_data",
    "docs",
    "blog",
)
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
    page and asks for the next one (``hint`` when the listing links none). ``missing`` is a
    path that does not exist, for sites without pagination.
    """

    model_config = ConfigDict(extra="forbid")
    template: str | None = None
    hint: int | None = None
    missing: str | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> PastEnd:
        if (self.template is None) == (self.missing is None):
            raise ValueError("past_end needs exactly one of template or missing")
        if self.template is not None and "{n}" not in self.template:
            raise ValueError("past_end.template needs {n}")
        return self


class Site(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str
    category: Literal[
        "practice",
        "shopify",
        "woocommerce",
        "bigcommerce",
        "magento",
        "jobs",
        "open_data",
        "docs",
        "blog",
    ]
    kind: str  # what the site is, by category only (such as "outdoor"); public files use this
    home: str = "/"
    listing: str
    items: str  # see battle.text.count_items
    past_end: PastEnd
    robots: RobotsCheck
    terms: TermsCheck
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
        paths = [self.home, self.listing]
        paths.append(self.past_end.template or self.past_end.missing or "")
        for p in paths:
            if not p.startswith("/"):
                raise ValueError(f"{self.host}: paths start with /: {p!r}")
            if PRIVATE_PATH.search(p):
                raise ValueError(f"{self.host}: private or search path {p!r}")
        if self.terms.result == "ban":
            raise ValueError(f"{self.host}: Terms forbid automated access; list it as skipped")
        return self

    def plan_reads(self) -> int:
        return 2 * 3  # three pages, two reads each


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
        if any(s.plan_reads() > MAX_PAGE_READS_PER_SITE for s in self.sites):
            raise ValueError("a site plans more page reads than allowed")
        return self


def load_sites(path: Path = SITES_FILE) -> SiteList:
    return SiteList.model_validate(yaml.safe_load(path.read_text("utf-8")))
