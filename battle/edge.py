"""Which edge or bot-defence product served a response, from its headers and cookie names.

This is the battle's own reading, independent of the guard's rules, used to break the catch
rate down by vendor. It names products by their public signatures only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping


def edge_vendor(headers: Mapping[str, str], cookie_names: Iterable[str]) -> str:
    h = {k.lower(): str(v).lower() for k, v in headers.items()}
    cookies = {c.lower() for c in cookie_names}
    server = h.get("server", "")
    via = h.get("via", "")
    if "x-datadome" in h or "datadome" in cookies:
        return "datadome"
    if any(c.startswith("_px") for c in cookies):
        return "human"
    if (
        "x-iinfo" in h
        or "incap" in h.get("x-cdn", "")
        or any(c.startswith(("incap_ses", "visid_incap")) for c in cookies)
    ):
        return "imperva"
    if "x-kasada-ac" in h or any(k.startswith("x-kpsdk") for k in h):
        return "kasada"
    if "cf-ray" in h or server == "cloudflare":
        return "cloudflare"
    if (
        "akamai" in server
        or any(k.startswith("x-akamai") for k in h)
        or cookies
        & {
            "_abck",
            "bm_sz",
            "ak_bmsc",
        }
    ):
        return "akamai"
    if "x-amzn-waf-action" in h or "x-amz-cf-id" in h or "cloudfront" in via:
        return "cloudfront"
    if "x-vercel-id" in h or server == "vercel":
        return "vercel"
    if (
        "fastly" in via
        or "x-fastly-request-id" in h
        or ("varnish" in via and h.get("x-served-by", "").startswith("cache-"))
    ):
        return "fastly"
    if "netlify" in server:
        return "netlify"
    if "x-shopid" in h or "shopify" in h.get("powered-by", ""):
        return "shopify"
    return "none"


# Bot-defence products by their public signatures (the protected tier). A content network
# alone (a cf-ray header, an Akamai server header) is not a bot defence; its bot product's
# cookies or headers are.
def bot_defence(headers: Mapping[str, str], cookie_names: Iterable[str]) -> str | None:
    h = {k.lower(): str(v).lower() for k, v in headers.items()}
    cookies = {c.lower() for c in cookie_names}
    if "x-datadome" in h or "datadome" in cookies:
        return "datadome"
    if any(c.startswith("_px") for c in cookies):
        return "human"
    if "x-iinfo" in h or any(
        c.startswith(("incap_ses", "visid_incap", "reese84")) for c in cookies
    ):
        return "imperva"
    if any(k.startswith("x-kpsdk") for k in h):
        return "kasada"
    if cookies & {"_abck", "bm_sz", "ak_bmsc", "bm_sv"}:
        return "akamai"
    if "x-amzn-waf-action" in h or "aws-waf-token" in cookies:
        return "aws"
    if "__cf_bm" in cookies or "cf-mitigated" in h or "cf_clearance" in cookies:
        return "cloudflare"
    if any(
        len(c) >= 8 and c.startswith("ts") and c[2:].isalnum() and c[2:4] == "01" for c in cookies
    ):
        return "f5"
    return None
