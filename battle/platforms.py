"""Store platforms: how to recognise one from its home page and where its listing is."""

from __future__ import annotations

import re
from dataclasses import dataclass

from battle.text import links


@dataclass(frozen=True)
class Platform:
    name: str
    listing: str | None  # a default listing path, or None: find one on the home page
    template_suffix: str  # appended to the listing path for page n (with {n})
    items: str  # battle.text.count_items spec


PLATFORMS = {
    "shopify": Platform(
        "shopify",
        "/collections/all",
        "?page={n}",
        r"""href=["'](?:https?://[^"'/]+)?/(?:[a-z]{2}(?:-[a-z]{2})?/)?(?:collections/[^"'/?#]+/)?products/([^"'/?#]+)""",
    ),
    "woocommerce": Platform(
        "woocommerce",
        "/shop/",
        "page/{n}/",
        r"""type-product\s+post-(\d+)|data-product_id=["'](\d+)""",
    ),
    "bigcommerce": Platform(
        "bigcommerce",
        None,
        "?page={n}",
        r"""data-entity-id=["'](\d+)|data-product-id=["'](\d+)""",
    ),
    "magento": Platform(
        "magento",
        None,
        "?p={n}",
        r"""data-product-id=["'](\d+)|product-item-info[^>]*?data-product-id=["'](\d+)""",
    ),
}


def detect(body: str, headers: dict[str, str]) -> str | None:
    """The store platform a home page shows, by its public signatures, or None."""
    low = body[:400_000].lower()
    h = {k.lower(): v.lower() for k, v in headers.items()}
    if "cdn.shopify.com" in low or "shopify.theme" in low or "x-shopify-stage" in h:
        return "shopify"
    if "cdn11.bigcommerce.com" in low or "bigcommerce.com/s-" in low:
        return "bigcommerce"
    if (
        "/wp-content/plugins/woocommerce" in low
        or "woocommerce-page" in low
        or ("woocommerce" in low and "wp-content" in low)
    ):
        return "woocommerce"
    if "mage/cookies" in low or "magento_" in low or '"mage-init"' in low or "x-magento-tags" in h:
        return "magento"
    return None


_SKIP_NAV = re.compile(
    r"(?:account|login|cart|checkout|search|blog|about|contact|faq|help|policy|policies|terms"
    r"|privacy|gift|wishlist|compare|brands?|careers|stores?|locator|sitemap|news|press|pages/)",
    re.I,
)


def category_candidates(body: str, base_url: str, platform: str, limit: int = 4) -> list[str]:
    """Same-host links from a home page that may be product listings (nav order)."""
    from urllib.parse import urlsplit

    host = urlsplit(base_url).hostname
    out: list[str] = []
    for url, text in links(body, base_url):
        parts = urlsplit(url)
        if parts.hostname != host or parts.query or not text:
            continue
        path = parts.path
        if path in ("", "/") or _SKIP_NAV.search(path) or "/products/" in path:
            continue
        if platform == "magento" and not path.endswith(".html"):
            continue
        if platform == "woocommerce" and "product-category" not in path and "shop" not in path:
            continue
        if platform == "bigcommerce" and path.count("/") > 3:
            continue
        if path not in out:
            out.append(path)
        if len(out) >= limit:
            break
    return out


# JavaScript frameworks by their public signatures in a page's HTML (the js tier).
FRAMEWORKS = (
    ("next", ("__next_data__", "/_next/static/")),
    ("nuxt", ("__nuxt__", "/_nuxt/", "data-n-head")),
    ("gatsby", ("___gatsby",)),
    ("docusaurus", ('content="docusaurus', "__docusaurus")),
    ("sveltekit", ("__sveltekit", "data-sveltekit")),
    ("remix", ("__remixcontext", "__remixmanifest")),
    ("astro", ("<astro-island",)),
    ("angular", (" ng-version=", "<app-root")),
    ("opendatasoft", ("ods-app", "opendatasoft")),
)
_SPA_ROOT = re.compile(r"<div\s+id=[\"'](?:root|app|__app|application)[\"'][^>]*>\s*</div>", re.I)


def framework(body: str, visible_chars: int) -> str | None:
    """The JavaScript framework a page is built with, or ``spa`` for a bare app shell."""
    low = body[:400_000].lower()
    for name, marks in FRAMEWORKS:
        if any(m in low for m in marks):
            return name
    if _SPA_ROOT.search(body) and visible_chars < 200:
        return "spa"
    return None
