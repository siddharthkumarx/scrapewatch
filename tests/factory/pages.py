"""Made-up web server answers with a known truth: good pages and bad pages.

A case is everything an integration hands to ``Watch.record_response``: URL, final URL,
status, headers, body bytes and the time the answer took, plus what the page truly is
(``truth``: ``ok`` or the guard label that names the problem) and the factors it was built
from. Cases come from ``pairs.all_pairs`` with a fixed seed, so every value of one factor
meets every value of every other at least once.

The vendor pages are written from the vendors' public page signatures (titles, element ids,
script paths) as the author remembers them; they are stand-ins, not copies, and a page here
can differ from what a vendor sends today. The numbers the factory gives are about these
pages only and are never mixed with the numbers measured on real sites (proof/).
"""

from __future__ import annotations

import json
import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .pairs import all_pairs
from .text import LANG_CODES, LANGS, Lang, paragraph, price, sentence

SEED = 1223
S = "https" + "://"  # kept apart: no line of this file holds a URL of a real host
HOST = "shop.test"
REFUSED = frozenset({"block", "challenge", "captcha", "rate_limit"})
ANY_BAD = frozenset(
    {"block", "challenge", "captcha", "rate_limit", "login", "consent", "empty", "redirect",
     "error_page", "error"}
)  # fmt: skip


@dataclass
class PageCase:
    """One made-up response and what it truly is."""

    id: str
    kind: str
    truth: str  # "ok", or the label that names the problem exactly
    accept: frozenset[str]  # labels of the right kind (the exact one among them)
    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    final_url: str | None = None
    elapsed_ms: float = 120.0
    factors: dict[str, Any] = field(default_factory=dict)
    note: str = ""

    @property
    def good(self) -> bool:
        """True for a page with nothing wrong."""
        return self.truth == "ok"


# --- shared page parts ---------------------------------------------------------------------


def _rng(*parts: object) -> random.Random:
    return random.Random(":".join(str(p) for p in (SEED, *parts)))


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _nav(lang: Lang, rng: random.Random, mega: bool) -> str:
    links = "".join(f'<li><a href="/c/{i}">{_esc(n)}</a></li>' for i, n in enumerate(lang.nav))
    if mega:
        links += "".join(
            f'<li><a href="/c/{i}/{j}">{_esc(rng.choice(lang.nouns))} '
            f"{_esc(rng.choice(lang.words))}</a></li>"
            for i in range(8)
            for j in range(14)
        )
    cart = rng.choice(["0", "0 items", ""])
    badge = f'<a class="cart" href="/cart"><span class="count">{cart}</span></a>' if cart else ""
    return (
        f'<header><a class="logo" href="/">Shop</a><nav><ul>{links}</ul></nav>'
        f'<form action="/search"><input type="search" name="q" '
        f'placeholder="{_esc(lang.search)}"></form>{badge}</header>'
    )


def _footer(lang: Lang, rng: random.Random, mega: bool, widget: str = "") -> str:
    text = paragraph(lang, rng, 900 if mega else 160)
    links = "".join(
        f'<a href="/info/{i}">{_esc(sentence(lang, rng, 2))}</a> ' for i in range(30 if mega else 4)
    )
    return (
        f"<footer><p>{_esc(text)}</p><p>{links}</p>"
        f'<form class="newsletter" action="/newsletter" method="post"><label>'
        f'{_esc(lang.newsletter)} <input type="email" name="email"></label>{widget}'
        f"<button>OK</button></form><p>&copy; 2026 Shop &middot; {_esc(lang.contact)}</p></footer>"
    )


def _doc(lang: Lang, title: str, body: str, head: str = "", meta_charset: str = "") -> str:
    meta = f'<meta charset="{meta_charset}">' if meta_charset else ""
    return (
        f'<!DOCTYPE html><html lang="{lang.html_lang}"><head>{meta}'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_esc(title)}</title>{head}</head><body>{body}</body></html>"
    )


def _site(
    lang: Lang,
    rng: random.Random,
    title: str,
    main: str,
    *,
    mega: bool = False,
    head: str = "",
    banner: str = "",
    widget: str = "",
    meta_charset: str = "",
) -> str:
    css = "<style>" + "".join(f".c{i}{{margin:{i}px;padding:0}}" for i in range(40)) + "</style>"
    plain_divs = rng.random() < 0.35  # a frame of <div>s named by class, as older themes build it
    body = f"{_nav(lang, rng, mega)}<main>{main}</main>{_footer(lang, rng, mega, widget)}{banner}"
    if plain_divs:
        for tag, name in (("header", "site-header"), ("nav", "main-nav"), ("footer", "footer")):
            body = body.replace(f"<{tag}>", f'<div class="{name}">').replace(f"</{tag}>", "</div>")
        body = body.replace("<main>", '<div id="content">').replace("</main>", "</div>")
    return _doc(lang, title, body, head=css + head, meta_charset=meta_charset)


def _pad(kib: int) -> str:
    """Inline CSS and script of about ``kib`` KiB with no visible text."""
    rule = ".x{display:block;margin:0 auto;padding:0;border:0;font:inherit;vertical-align:baseline}"
    js = "function f(a,b){return a+b}window.q=window.q||[];window.q.push(f(1,2));"
    half = kib * 512
    return (
        f"<style>{rule * (half // len(rule) + 1)}</style>"
        f"<script>{js * (half // len(js) + 1)}</script>"
    )


def _encode(text: str, lang: Lang, encoding: str) -> tuple[bytes, str]:
    """Body bytes and the charset to declare ('' for none) for an encoding factor value."""
    if encoding.startswith("legacy"):
        enc = lang.legacy_encoding
        return text.encode(enc, errors="xmlcharrefreplace"), enc
    if encoding == "utf8_bom":
        return b"\xef\xbb\xbf" + text.encode("utf-8"), ""
    return text.encode("utf-8"), "" if encoding == "undeclared" else "utf-8"


# --- good pages ----------------------------------------------------------------------------

GOOD_KINDS = (
    "shop_listing", "product", "article", "table", "search", "api_list", "api_item", "feed",
    "reference", "forum", "plain_html",
)  # fmt: skip
ADVERSARIAL_GOOD = frozenset({"reference", "forum"})  # good pages that talk about refusals
NOT_HTML = frozenset({"api_list", "api_item", "feed"})
GOOD_FACTORS: dict[str, tuple[Any, ...]] = {
    "kind": GOOD_KINDS,
    "lang": LANG_CODES,
    "length": ("short", "medium", "long", "huge"),
    "banner": ("none", "bar", "modal"),
    "widget": ("none", "recaptcha_v3", "recaptcha_form", "hcaptcha_form", "turnstile_form"),
    "cdn": ("none", "cloudflare", "akamai", "datadome", "imperva", "human", "aws", "kasada"),
    "encoding": ("utf8_header", "utf8_meta", "legacy_header", "legacy_meta", "utf8_bom",
                 "undeclared"),
    "cache": ("none", "hit", "aged"),
    "speed": ("fast", "slow"),
}  # fmt: skip
REPLICATES = 3  # the all-pairs set is built this many times, each with its own seed
_TEXT_CHARS = {"short": 260, "medium": 3500, "long": 24000, "huge": 30000}


def _good_valid(case: Mapping[str, Any]) -> bool:
    if case.get("kind") in NOT_HTML:
        if case.get("banner", "none") != "none" or case.get("widget", "none") != "none":
            return False
        if case.get("encoding", "utf8_header") not in ("utf8_header", "undeclared"):
            return False
    return True


def _banner(lang: Lang, rng: random.Random, kind: str) -> str:
    if kind == "none":
        return ""
    if kind == "bar":
        return (
            f'<div id="cookie-bar" role="dialog"><p>{_esc(lang.cookie_bar)}</p>'
            f"<button>{_esc(lang.accept)}</button><button>{_esc(lang.reject)}</button>"
            f'<a href="/cookies">Cookie preferences</a></div>'
        )
    partners = paragraph(lang, rng, 700)
    lead = "We value your privacy. " if lang.code == "en" else ""
    return (
        f'<div id="consent-modal" role="dialog" aria-modal="true"><h2>{_esc(lang.cookie_bar)}</h2>'
        f"<p>{lead}{_esc(partners)}</p><button>{_esc(lang.accept)}</button>"
        f"<button>{_esc(lang.reject)}</button></div>"
    )


def _widget(kind: str) -> tuple[str, str]:
    """(head html, form html) of a captcha script that guards a form and blocks nothing."""
    if kind == "recaptcha_v3":
        return (
            '<script src="//www.google.com/recaptcha/api.js?render=6LcAAAAAAAAAAAAA" async>'
            "</script><style>.grecaptcha-badge{visibility:hidden}</style>",
            "",
        )
    if kind == "recaptcha_form":
        return (
            '<script src="//www.google.com/recaptcha/api.js" async defer></script>',
            '<div class="g-recaptcha" data-sitekey="6LcBBBBBBBBBBBBB" data-size="invisible"></div>',
        )
    if kind == "hcaptcha_form":
        return (
            '<script src="//js.hcaptcha.com/1/api.js" async defer></script>',
            '<div class="h-captcha" data-sitekey="10000000-ffff-ffff-ffff-000000000001"></div>',
        )
    if kind == "turnstile_form":
        return (
            '<script src="//challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>',
            '<div class="cf-turnstile" data-sitekey="0x4AAAAAAAAAAAAAAAAAAAAA"></div>',
        )
    return "", ""


def _cdn_good(cdn: str, rng: random.Random) -> tuple[dict[str, str], str]:
    """(headers, body html) a protected site adds to a page it serves normally."""
    ray = f"{rng.getrandbits(64):016x}"
    if cdn == "cloudflare":
        return (
            {"server": "cloudflare", "cf-ray": f"{ray}-FRA", "cf-cache-status": "DYNAMIC",
             "set-cookie": f"__cf_bm={ray}; path=/; HttpOnly; Secure"},
            "<script>(function(){var a=document.createElement('script');a.src="
            "'/cdn-cgi/challenge-platform/scripts/jsd/main.js';document.head.appendChild(a);"
            f"window.__CF$cv$params={{r:'{ray}',t:'MTcwMDAwMDAwMA=='}};}})();</script>",
        )  # fmt: skip
    if cdn == "akamai":
        return (
            {"server": "AkamaiGHost", "x-akamai-transformed": "9 12345 0 pmb=mRUM,1",
             "set-cookie": f"ak_bmsc={ray}; Path=/; HttpOnly, bm_sv={ray}; Path=/, _abck={ray}~0~"},
            f'<script src="/akam/13/{ray[:8]}" defer></script>',
        )  # fmt: skip
    if cdn == "datadome":
        csp = (
            '<meta http-equiv="Content-Security-Policy" content="frame-src \'self\' '
            "geo.captcha-delivery.com; script-src 'self' js.datadome.co ct.captcha-delivery.com\">"
            if rng.random() < 0.5
            else ""
        )
        return (
            {"x-datadome": "protected", "set-cookie": f"datadome={ray}; Max-Age=31536000; Path=/"},
            f"{csp}<script>window.ddjskey='{ray[:30].upper()}';window.ddoptions={{}};</script>"
            '<script src="//js.datadome.co/tags.js" async></script>',
        )
    if cdn == "imperva":
        return (
            {"x-cdn": "Imperva", "x-iinfo": "10-123456-0 0NNN RT(1700000000000 12) q(0 0 0 0)",
             "set-cookie": f"visid_incap_123456={ray}; path=/, incap_ses_123_123456={ray}; path=/"},
            '<script src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3" async>'
            "</script>",
        )  # fmt: skip
    if cdn == "human":
        return (
            {"set-cookie": f"_pxhd={ray}; path=/, _pxvid={ray}; path=/"},
            "<script>window._pxAppId='PXa1b2c3d4';</script>"
            '<script src="/a1b2c3d4/init.js" async></script>',
        )
    if cdn == "aws":
        return (
            {"x-cache": "Hit from cloudfront", "via": "1.1 abc123.cloudfront.net (CloudFront)",
             "x-amz-cf-id": ray},
            '<script src="//a1b2c3.d4e5f6.eu-west-1.token.awswaf.com/a1b2c3/d4e5f6/challenge.js" '
            "defer></script>",
        )  # fmt: skip
    if cdn == "kasada":
        return (
            {},
            '<script src="/149e9513-01fa-4fb0-aad4-566afd725d1b/2d206a39-8ed7-437e-a3be-'
            '862e0f06eea3/p.js"></script><script>window.KPSDK=window.KPSDK||{};</script>',
        )
    return {}, ""


def _products(lang: Lang, rng: random.Random, n: int) -> str:
    items = []
    for i in range(n):
        name = f"{rng.choice(lang.nouns)} {rng.choice(lang.words)}"
        items.append(
            f'<li class="product"><a href="/p/{rng.randint(1000, 99999)}"><img src="/i/{i}.jpg" '
            f'alt=""><h3>{_esc(name)}</h3></a><span class="price">'
            f"{_esc(price(lang, rng.uniform(9, 240)))}</span>"
            f"<button>{_esc(lang.add_to_cart)}</button></li>"
        )
    return '<ul class="products">' + "".join(items) + "</ul>"


_REFERENCE_TITLES = (
    "403 Forbidden - HTTP reference",
    "404 Not Found | Web docs",
    "Access Denied: what the message means",
    "Just a moment... what is this page and why do I see it?",
    "429 Too Many Requests explained",
    "Error 404 - how to design a helpful page",
    "Pardon Our Interruption: a history of the bot page",
    "Soft 404s and how crawlers see them",
)
_FORUM_QUOTES = (
    "Too many requests",
    "Rate limit exceeded",
    "No products were found matching your selection.",
    "The requested URL was rejected. Please consult with your administrator.",
    "Access Denied. You don't have permission to access this page on this server.",
    "No results found",
    "Request unsuccessful. Incapsula incident ID: 123-456",
    "Sorry, you have been blocked",
    "0 results",
    "We value your privacy",
)


def _good_html(case: Mapping[str, Any], lang: Lang, rng: random.Random) -> tuple[str, str]:
    """(title, main html) of a good HTML page."""
    kind, chars = case["kind"], _TEXT_CHARS[case["length"]]
    if kind == "shop_listing":
        n = {"short": 3, "medium": 24, "long": 160, "huge": 200}[case["length"]]
        title = f"{lang.nav[2]} | Shop"
        return title, f"<h1>{_esc(lang.nav[2])}</h1><p>{n} {_esc(lang.results)}</p>" + _products(
            lang, rng, n
        )
    if kind == "product":
        name = f"{rng.choice(lang.nouns)} {rng.choice(lang.words)}"
        return f"{name} | Shop", (
            f'<article class="product-detail"><h1>{_esc(name)}</h1><p class="price">'
            f"{_esc(price(lang, rng.uniform(9, 240)))}</p><p>{_esc(paragraph(lang, rng, chars))}"
            f"</p><button>{_esc(lang.add_to_cart)}</button></article>"
        )
    if kind == "article":
        head = sentence(lang, rng, 7).rstrip(lang.stop)
        paras = "".join(
            f"<p>{_esc(paragraph(lang, rng, 420))}</p>" for _ in range(max(1, chars // 420))
        )
        return f"{head} - News", f"<article><h1>{_esc(head)}</h1>{paras}</article>"
    if kind == "table":
        rows = max(4, chars // 40)
        cells = "".join(
            f"<tr><td>{_esc(rng.choice(lang.nouns))}</td><td>{rng.randint(0, 9999)}</td>"
            f"<td>{rng.uniform(0, 100):.1f}</td><td>{rng.choice(['0 items', '12', '7'])}</td></tr>"
            for _ in range(rows)
        )
        return f"{lang.nav[5]} - data", (
            f"<h1>{_esc(lang.nav[5])}</h1><table><thead><tr><th>A</th><th>B</th><th>C</th>"
            f"<th>D</th></tr></thead><tbody>{cells}</tbody></table>"
        )
    if kind == "search":
        n = {"short": 2, "medium": 20, "long": 120, "huge": 150}[case["length"]]
        q = rng.choice(lang.nouns)
        return f"{lang.search}: {q} | Shop", (
            f"<h1>{_esc(lang.search)}: {_esc(q)}</h1><p>{n} {_esc(lang.results)}</p>"
            + _products(lang, rng, n)
        )
    if kind == "reference":
        title = rng.choice(_REFERENCE_TITLES)
        paras = "".join(
            f"<p>{_esc(paragraph(lang, rng, 400))}</p>" for _ in range(max(1, chars // 400))
        )
        return title, (
            f"<article><h1>{_esc(title.split(' | ')[0])}</h1><p>The server answers "
            f"<code>403 Forbidden</code>, <code>404 Not Found</code> or "
            f"<code>429 Too Many Requests</code>; a page titled Access Denied or Just a moment... "
            f"is the usual sign.</p>{paras}</article>"
        )
    if kind == "plain_html":
        head = sentence(lang, rng, 5).rstrip(lang.stop)
        paras = "".join(
            f"<p>{_esc(paragraph(lang, rng, 300))}\n" for _ in range(max(1, chars // 300))
        )
        return head, f"<h1>{_esc(head)}</h1>{paras}"
    # forum: a thread whose posts quote the words of refusal pages
    posts = []
    for i in range(max(2, chars // 500)):
        quote = rng.choice(_FORUM_QUOTES)
        posts.append(
            f'<div class="post"><p class="author">user{i}</p><blockquote>{_esc(quote)}'
            f"</blockquote><p>{_esc(paragraph(lang, rng, 380))}</p></div>"
        )
    title = f"{rng.choice(_FORUM_QUOTES)} - {lang.nav[6]} forum"
    return title, f"<h1>{_esc(title)}</h1>" + "".join(posts)


def _good_data(case: Mapping[str, Any], lang: Lang, rng: random.Random) -> tuple[str, str]:
    """(content type, text) of a good API or feed answer."""
    kind = case["kind"]
    n = {"short": 2, "medium": 40, "long": 400, "huge": 1500}[case["length"]]
    items = [
        {
            "id": rng.randint(1000, 99999),
            "title": f"{rng.choice(lang.nouns)} {rng.choice(lang.words)}",
            "price": round(rng.uniform(9, 240), 2),
            "currency": lang.currency,
            "in_stock": rng.random() < 0.8,
            "error_rate": 0,
            "tags": [rng.choice(lang.words) for _ in range(3)],
        }
        for _ in range(n)
    ]
    if kind == "api_item":
        item = {**items[0], "description": paragraph(lang, rng, _TEXT_CHARS[case["length"]])}
        wrap = rng.choice(["bare", "data", "status"])
        if wrap == "bare":
            payload: Any = item
        elif wrap == "data":
            payload = {"data": item, "error": None, "errors": []}
        else:
            payload = {"status": "ok", "success": True, "message": "", "result": item}
        return rng.choice(["application/json", "application/json; charset=utf-8"]), json.dumps(
            payload, ensure_ascii=False
        )
    if kind == "api_list":
        wrap = rng.choice(["array", "items", "data", "graphql"])
        if wrap == "array":
            payload = items
        elif wrap == "items":
            payload = {"items": items, "total": n, "page": 1, "error": None}
        elif wrap == "data":
            payload = {"success": True, "errors": [], "data": items, "meta": {"count": n}}
        else:
            payload = {"data": {"products": {"edges": [{"node": it} for it in items]}}}
        return rng.choice(["application/json", "application/vnd.api+json", "text/json"]), (
            json.dumps(payload, ensure_ascii=False)
        )
    entries = "".join(
        f"<item><title>{_esc(str(it['title']))}</title><link>{S}{HOST}/p/{it['id']}</link>"
        f"<description>{_esc(sentence(lang, rng, 14))}</description></item>"
        for it in items
    )
    return rng.choice(["application/rss+xml", "application/xml", "text/xml"]), (
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Shop</title>'
        f"<link>{S}{HOST}/</link>{entries}</channel></rss>"
    )


def build_good(case: Mapping[str, Any], index: int) -> PageCase:
    """A page with nothing wrong, from one combination of the good factors."""
    rng = _rng("good", index)
    lang = LANGS[case["lang"]]
    cdn_headers, cdn_body = _cdn_good(case["cdn"], rng)
    path = {
        "shop_listing": "/c/women?page=2", "product": f"/p/{rng.randint(1000, 99999)}",
        "article": "/news/2026/12/story", "table": "/data/stock", "search": "/search?q=jacket",
        "api_list": "/api/v2/products?page=2", "api_item": "/api/v2/products/4711",
        "feed": "/feed.xml", "reference": "/docs/http/status", "forum": "/forum/t/88231",
        "plain_html": "/~lee/notes.html",
    }[case["kind"]]  # fmt: skip
    if case["kind"] in NOT_HTML:
        ctype, text = _good_data(case, lang, rng)
        body = text.encode("utf-8")
        if case["encoding"] == "utf8_header" and "charset" not in ctype:
            ctype += "; charset=utf-8"
    else:
        title, main = _good_html(case, lang, rng)
        head, form_widget = _widget(case["widget"])
        if case["length"] == "huge":
            head += _pad(90)  # more inline script and style than the guard's window holds
        mega = rng.random() < 0.4
        text_body, charset = "", ""
        declared = {"utf8_meta": "utf-8", "legacy_meta": lang.legacy_encoding}.get(
            case["encoding"], ""
        )
        guarded = (
            f'<form action="/guestbook" method="post"><textarea name="note"></textarea>'
            f"{form_widget}<button>OK</button></form>"
            if form_widget
            else ""
        )
        if case["kind"] == "plain_html":
            # A page written by hand: no site frame, and the end tags HTML lets one leave out
            # (</p>, </body>, </html>) are left out.
            meta = f'<meta charset="{declared}">' if declared else ""
            text_body = (
                f"<!DOCTYPE html><html lang={lang.html_lang}><head>{meta}<title>{_esc(title)}"
                f"</title>{head}<body>{main}{cdn_body}{guarded}"
                f"{_banner(lang, rng, case['banner'])}<hr><address>{_esc(lang.contact)}</address>\n"
            )
        else:
            text_body = _site(
                lang, rng, title, main + cdn_body, mega=mega, head=head,
                banner=_banner(lang, rng, case["banner"]), widget=form_widget,
                meta_charset=declared,
            )  # fmt: skip
        body, charset = _encode(text_body, lang, case["encoding"])
        in_header = case["encoding"] in ("utf8_header", "legacy_header")
        ctype = "text/html" + (f"; charset={charset}" if in_header and charset else "")
    headers = {"content-type": ctype, "content-length": str(len(body)), **cdn_headers}
    if case["cache"] == "hit":
        headers.update({"age": "120", "cache-control": "public, max-age=300", "x-cache": "HIT"})
    elif case["cache"] == "aged":  # three days old and allowed to be: the page may be kept a week
        headers.update({"age": "259200", "cache-control": "public, max-age=604800",
                        "cf-cache-status": "HIT"})  # fmt: skip
    return PageCase(
        id=f"good-{index:04d}",
        kind=case["kind"],
        truth="ok",
        accept=frozenset({"ok"}),
        url=f"{S}{HOST}{path}",
        status=200,
        headers=headers,
        body=body,
        elapsed_ms=9400.0 if case["speed"] == "slow" else 140.0,
        factors=dict(case),
    )


def good_combos(seed: int = SEED) -> list[dict[str, Any]]:
    """The factor combinations of the good pages (``REPLICATES`` all-pairs sets)."""
    out: list[dict[str, Any]] = []
    for rep in range(REPLICATES):
        out += all_pairs(GOOD_FACTORS, seed=seed + 100 * rep, valid=_good_valid)
    return out


def good_cases(seed: int = SEED) -> list[PageCase]:
    """Every good page: all pairs of the good factors, ``REPLICATES`` times."""
    return [build_good(c, i) for i, c in enumerate(good_combos(seed))]


# --- bad pages -----------------------------------------------------------------------------

REFUSAL_KINDS = (
    "cf_challenge", "cf_turnstile", "cf_block", "akamai_block", "akamai_challenge", "datadome",
    "human", "imperva", "f5", "kasada", "aws_waf", "recaptcha_gate", "hcaptcha_gate",
    "server_denied", "bot_notice", "rate_limited", "checkpoint", "firewall", "maintenance",
)  # fmt: skip
OTHER_BAD_KINDS = (
    "login_wall", "consent_wall", "empty_list", "soft_404", "other_country", "half_page",
    "stale_cache", "json_error", "json_empty",
)  # fmt: skip
BAD_FACTORS: dict[str, tuple[Any, ...]] = {
    "kind": REFUSAL_KINDS + OTHER_BAD_KINDS,
    "status": (200, 202, 403, 429, 503),
    "skin": ("bare", "padded", "site", "megasite"),
    "lang": LANG_CODES,
    "ctype": ("html", "missing", "plain"),
    "encoding": ("utf8_header", "legacy_header", "undeclared"),
    "variant": (0, 1, 2, 3),
}
_JSON_KINDS = frozenset({"json_error", "json_empty"})


_SCRIPT_ONLY = frozenset({"cf_challenge", "akamai_challenge", "datadome", "kasada"})
_SCRIPT_ONLY_VARIANTS = frozenset({("imperva", 2), ("aws_waf", 0), ("aws_waf", 1), ("aws_waf", 3)})


def _bad_valid(case: Mapping[str, Any]) -> bool:
    kind = case.get("kind")
    script_only = kind in _SCRIPT_ONLY or (kind, case.get("variant")) in _SCRIPT_ONLY_VARIANTS
    if script_only and case.get("skin") in ("site", "megasite"):
        # An interstitial that is a script and nothing to read is sent by the edge alone,
        # never inside the site's own frame.
        return False
    if kind in OTHER_BAD_KINDS:
        # These are problems of pages that answer 200 in the site's own look.
        if case.get("status", 200) != 200 or case.get("ctype", "html") != "html":
            return False
        if case.get("skin", "site") not in ("site", "megasite"):
            return False
        if kind in _JSON_KINDS and case.get("encoding", "utf8_header") == "legacy_header":
            return False
    return True


def _refusal(
    kind: str, v: int, lang: Lang, rng: random.Random
) -> tuple[str, str, str, dict[str, str], str]:
    """(exact label, title, body html, headers, head html) of a refusal page."""
    ray = f"{rng.getrandbits(64):016x}"
    if kind == "cf_challenge":
        title = ["Just a moment...", "Just a moment...", "Just a moment...", "Einen Moment..."][v]
        body = (
            '<div class="main-wrapper" role="main"><div class="main-content"><noscript>'
            '<div class="h2"><span id="challenge-error-text">Enable JavaScript and cookies to '
            "continue</span></div></noscript></div></div><script>(function(){window._cf_chl_opt="
            f"{{cvId:'3',cZone:'{HOST}',cType:'managed',cRay:'{ray}',cUPMDTk:"
            f"'/?__cf_chl_tk={ray}'}};var cpo=document.createElement('script');cpo.src="
            f"'/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1?ray={ray}';"
            "document.getElementsByTagName('head')[0].appendChild(cpo);}());</script>"
        )
        headers = [
            {"server": "cloudflare", "cf-ray": f"{ray}-FRA", "cf-mitigated": "challenge"},
            {"server": "cloudflare", "cf-ray": f"{ray}-FRA"},
            {},
            {"server": "cloudflare"},
        ][v]
        return "challenge", title, body, headers, '<meta http-equiv="refresh" content="390">'
    if kind == "cf_turnstile":
        title = ["Verify you are human", "Just a moment...", "Shop", lang.verify][v]
        body = (
            f"<h1>{_esc(HOST)}</h1><p>Verify you are human by completing the action below.</p>"
            '<div class="cf-turnstile" data-sitekey="0x4AAAAAAAAAAAAAAAAAAAAA"></div>'
            f"<p>{_esc(HOST)} needs to review the security of your connection before "
            "proceeding.</p>"
        )
        return (
            "captcha",
            title,
            body,
            [{"server": "cloudflare"}, {}][v % 2],
            ('<script src="//challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>'),
        )
    if kind == "cf_block":
        if v == 2:
            title = f"Access denied | {HOST} used Cloudflare to restrict access"
            inner = (
                "<h1>Error 1015</h1><h2>You are being rate limited</h2><p>The owner of this "
                f"website ({HOST}) has banned you temporarily from accessing this website.</p>"
            )
            label = "rate_limit"
        elif v == 3:
            title = f"Access denied | {HOST} used Cloudflare to restrict access"
            inner = (
                "<h1>Error 1020</h1><h2>Access denied</h2><p>This website is using a security "
                "service to protect itself from online attacks.</p>"
            )
            label = "block"
        else:
            title = "Attention Required! | Cloudflare"
            inner = (
                f"<h1>Sorry, you have been blocked</h1><h2>You are unable to access {HOST}</h2>"
                "<h2>Why have I been blocked?</h2><p>This website is using a security service to "
                "protect itself from online attacks. The action you just performed triggered the "
                "security solution. There are several actions that could trigger this block "
                "including submitting a certain word or phrase, a SQL command or malformed data."
                "</p><h2>What can I do to resolve this?</h2><p>You can email the site owner to "
                "let them know you were blocked. Please include what you were doing when this "
                "page came up and the Cloudflare Ray ID found at the bottom of this page.</p>"
            )
            label = "block"
        body = (
            f'<div id="cf-wrapper"><div class="cf-error-details cf-error-overview">{inner}</div>'
            f'<div class="cf-error-footer"><p>Cloudflare Ray ID: <strong>{ray}</strong> &bull; '
            "Your IP: 192.0.2.7 &bull; Performance &amp; security by Cloudflare</p></div></div>"
        )
        return label, title, body, [{"server": "cloudflare"}, {}][v % 2], ""
    if kind == "akamai_block":
        ref = f"18.{ray[:8]}.1700000000.{ray[8:16]}"
        if v in (0, 2):  # the reference as the edge writes it: with character references
            enc = ref.replace(".", "&#46;")
            body = (
                "<H1>Access Denied</H1>\n \nYou don't have permission to access "
                f'"http&#58;&#47;&#47;{HOST.replace(".", "&#46;")}&#47;products" on this server.'
                f"<P>\nReference&#32;&#35;{enc}\n<P>https&#58;&#47;&#47;errors&#46;edgesuite&#46;"
                f"net&#47;{enc}</P>"
            )
        else:
            body = (
                "<H1>Access Denied</H1>You don't have permission to access this page on this "
                f"server.<P>Reference #{ref}<P>{S}errors.edgesuite.net/{ref}</P>"
            )
        return "block", "Access Denied", body, [{"server": "AkamaiGHost"}, {}][v // 2], ""
    if kind == "akamai_challenge":
        frame = (
            '<iframe id="sec-cpt-if" provider="crypto" class="crypto" data-duration=5 '
            f'src="/_sec/cp_challenge/ak-challenge-4-4.htm?v={ray}"></iframe>'
        )
        box = "sec-if-cpt-container" if v in (0, 1) else "sec-if-container"
        body = (
            '<div class="sec-container"><div id="sec-text-container"></div>'
            f'<div id="{box}">{frame}</div></div>'
        )
        cookies = {"set-cookie": f"sec_cpt={ray}; Path=/"} if v in (1, 2) else {}
        return (
            "challenge",
            "Challenge Validation",
            body,
            cookies,
            ('<script async src="/_sec/cp_challenge/sec-cpt-4-4.js"></script>'),
        )
    if kind == "datadome":
        mode = "i" if v == 1 else "c"
        body = (
            '<p id="cmsg">Please enable JS and disable any ad blocker</p>'
            f"<script data-cfasync=\"false\">var dd={{'rt':'{mode}','cid':'{ray}','hsh':'A1B2',"
            f"'t':'bv','s':12345,'host':'geo.captcha-delivery.com'}}</script>"
            f'<script data-cfasync="false" src="//ct.captcha-delivery.com/{mode}.js"></script>'
        )
        headers = {} if v == 3 else {"x-datadome": "protected", "set-cookie": f"datadome={ray}"}
        return "captcha", HOST, body, headers, ""
    if kind == "human":
        title = [
            "Access to this page has been denied", "Access to this page has been denied.",
            "Please verify you are a human", "Shop",
        ][v]  # fmt: skip
        body = (
            "<script>window._pxAppId='PXa1b2c3d4';window._pxJsClientSrc='/a1b2c3d4/init.js';"
            f"window._pxHostUrl='/a1b2c3d4/xhr';window._pxUuid='{ray}';</script>"
            '<div class="px-captcha-container"><div class="px-captcha-header">Before we '
            'continue...</div><div class="px-captcha-message">Press &amp; Hold to confirm you are '
            'a human (and not a bot).</div><div id="px-captcha"></div><div '
            f'class="px-captcha-refid">Reference ID {ray}</div></div>'
        )
        return "captcha", title, body, {}, ""
    if kind == "imperva":
        if v == 1:
            body = (
                "<h1>Pardon Our Interruption</h1><p>As you were browsing something about your "
                "browser made us think you were a bot. There are a few reasons this might happen:"
                "</p><ul><li>You're a power user moving through this website with super-human "
                "speed.</li><li>You've disabled cookies in your web browser.</li><li>A "
                "third-party browser plugin is preventing JavaScript from running.</li></ul>"
                "<p>To regain access, please make sure that cookies and JavaScript are enabled "
                "before reloading the page.</p>"
            )
            return "block", "Pardon Our Interruption", body, {}, ""
        incident = f"{rng.randint(10**17, 10**18)}-{rng.randint(10**17, 10**18)}"
        script = (
            '<script src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3"></script>'
        )
        if v == 2:
            return "challenge", "", "", {"x-cdn": "Imperva"}, script
        body = (
            '<iframe id="main-iframe" src="/_Incapsula_Resource?CWUDNSAI=23&xinfo=10-1-0&'
            f'incident_id={incident}&edet=12&cinfo=04000000" frameborder=0 width="100%" '
            f'height="100%">Request unsuccessful. Incapsula incident ID: {incident}</iframe>'
        )
        headers = {} if v == 3 else {"x-cdn": "Imperva", "x-iinfo": "10-1-0 0NNN"}
        return "block", "", body, headers, '<META NAME="ROBOTS" CONTENT="NOINDEX, NOFOLLOW">'
    if kind == "f5":
        support = rng.randint(10**18, 10**19)
        body = (
            "The requested URL was rejected. Please consult with your administrator.<br><br>"
            f"Your support ID is: {support}<br><br><a href='javascript:history.back();'>"
            "[Go Back]</a>"
        )
        return "block", "Request Rejected", body, {}, ""
    if kind == "kasada":
        body = (
            "<script>window.KPSDK={};KPSDK.now=typeof performance!=='undefined'&&performance.now"
            "?performance.now.bind(performance):Date.now.bind(Date);KPSDK.start=KPSDK.now();"
            '</script><script src="/149e9513-01fa-4fb0-aad4-566afd725d1b/2d206a39-8ed7-437e-'
            f'a3be-862e0f06eea3/ips.js?tkrm_alpekz_s1.3={ray}"></script>'
        )
        return "challenge", "", body, {}, ""
    if kind == "aws_waf":
        if v == 2:
            body = (
                "<H1>403 ERROR</H1><H2>The request could not be satisfied.</H2><HR noshade "
                'size="1px">Request blocked. We can\'t connect to the server for this app or '
                "website at this time. There might be too much traffic or a configuration error. "
                'Try again later, or contact the app or website owner.<BR clear="all"><HR '
                f'noshade size="1px"><PRE>Generated by cloudfront (CloudFront)\nRequest ID: {ray}'
                "</PRE>"
            )
            return "block", "ERROR: The request could not be satisfied", body, {
                "x-cache": "Error from cloudfront", "via": "1.1 abc.cloudfront.net (CloudFront)",
            }, ""  # fmt: skip
        action = "captcha" if v == 1 else "challenge"
        body = (
            '<div id="challenge-container"></div><noscript><h1>JavaScript is disabled</h1>In '
            "order to continue, we need to verify that you're not a robot. This requires "
            "JavaScript. Enable JavaScript and then reload the page.</noscript><script>"
            "AwsWafIntegration.saveReferrer();AwsWafIntegration.checkForceRefresh().then(()=>{"
            "window.location.reload(true);});</script>"
        )
        headers = {} if v == 3 else {"x-amzn-waf-action": action}
        return (
            action,
            "Human Verification" if v == 1 else "",
            body,
            headers,
            (
                f'<script src="//a1b2c3.d4e5f6.eu-west-1.token.awswaf.com/a1b2/{action}.js">'
                "</script>"
            ),
        )
    if kind in ("recaptcha_gate", "hcaptcha_gate"):
        cls = "g-recaptcha" if kind == "recaptcha_gate" else "h-captcha"
        title = ["Are you a robot?", lang.verify, "Shop", "Security check"][v]
        body = (
            f'<h1>{_esc(title)}</h1><p>{_esc(lang.verify)}</p><form method="post" action="/verify">'
            f'<div class="{cls}" data-sitekey="6LcCCCCCCCCCCCCC"></div><button>OK</button></form>'
        )
        return "captcha", title, body, {}, ""
    if kind == "server_denied":
        if v == 0:
            return (
                "block",
                "403 Forbidden",
                ("<center><h1>403 Forbidden</h1></center><hr><center>nginx</center>"),
                {"server": "nginx"},
                "",
            )
        if v == 1:
            return (
                "block",
                "403 Forbidden",
                (
                    "<h1>Forbidden</h1><p>You don't have permission to access this resource.</p>"
                    "<hr>"
                    "<address>Apache Server at shop.test Port 443</address>"
                ),
                {"server": "Apache"},
                "",
            )
        if v == 2:
            return (
                "block",
                "403 - Forbidden: Access is denied.",
                (
                    "<h2>403 - Forbidden: Access is denied.</h2><h3>You do not have permission to "
                    "view this directory or page using the credentials that you supplied.</h3>"
                ),
                {"server": "Microsoft-IIS/10.0"},
                "",
            )
        return "block", lang.denied, f"<h1>{_esc(lang.denied)}</h1>", {}, ""
    if kind == "bot_notice":
        title, text = [
            ("Unusual traffic", "Our systems have detected unusual traffic from your computer "
             "network. Please try your request again later."),
            ("Robot or human?", "Activate and hold the button to confirm that you're human. "
             "Thank You!"),
            ("Blocked", "Sorry, you have been blocked. Automated access to this page was "
             "denied."),
            (lang.verify, lang.verify + lang.stop),
        ][v]  # fmt: skip
        return "block", title, f"<h1>{_esc(title)}</h1><p>{_esc(text)}</p>", {}, ""
    if kind == "rate_limited":
        if v == 0:
            return (
                "rate_limit",
                "429 Too Many Requests",
                ("<center><h1>429 Too Many Requests</h1></center><hr><center>nginx</center>"),
                {"server": "nginx"},
                "",
            )
        if v == 1:
            return (
                "rate_limit",
                "Rate limit exceeded",
                (
                    "<h1>Rate limit exceeded</h1><p>You have sent too many requests in a given "
                    "amount of time.</p>"
                ),
                {},
                "",
            )
        if v == 2:
            return "rate_limit", lang.too_many, f"<h1>{_esc(lang.too_many)}</h1>", {}, ""
        return (
            "rate_limit",
            "Slow down",
            (
                "<h1>Whoa there, slow down!</h1><p>You are being rate limited. Try again in a few "
                "minutes.</p>"
            ),
            {"retry-after": "120"},
            "",
        )
    if kind == "checkpoint":
        title, text = [
            ("Checking your browser", f"Checking your browser before accessing {HOST}. This "
             "process is automatic. Your browser will redirect to your requested content "
             "shortly. Please allow up to 5 seconds."),
            ("Making sure you're not a bot!", "Making sure you're not a bot! Calculating... "
             "You are seeing this because the administrator of this website has set up a "
             "system to protect the server against the scourge of automated requests."),
            ("Security Checkpoint", "We're verifying your browser. This will only take a "
             "moment."),
            ("One more step", "Please complete the security check to access the site."),
        ][v]  # fmt: skip
        body = (
            f"<h1>{_esc(title)}</h1><p>{_esc(text)}</p><script>setTimeout(function(){{"
            "document.cookie='chk=1';location.reload()},4000)</script>"
        )
        return "challenge", title, body, {}, ""
    if kind == "firewall":
        title, text = [
            ("Website Firewall - Access Denied", "Access Denied - Website Firewall. If you are "
             "the site owner (or you manage this site), please whitelist your IP or if you "
             "think this block is an error please open a support ticket. Block reason: Access "
             "from your IP address has been blocked."),
            ("Your access to this site has been limited", "Your access to this site has been "
             "limited by the site owner. Your access to this service has been limited. (HTTP "
             "response code 503) If you think you have been blocked in error, contact the "
             "owner of this site for assistance."),
            ("Not Acceptable!", "Not Acceptable! An appropriate representation of the "
             "requested resource could not be found on this server. This error was generated "
             "by Mod_Security."),
            ("Request blocked", "This request was blocked by the security rules. Incident ID "
             f"{ray}."),
        ][v]  # fmt: skip
        return "block", title, f"<h1>{_esc(title)}</h1><p>{_esc(text)}</p>", {}, ""
    # maintenance
    if v == 0:
        return (
            "error_page",
            "503 Service Temporarily Unavailable",
            (
                "<center><h1>503 Service Temporarily Unavailable</h1></center><hr><center>nginx"
                "</center>"
            ),
            {"server": "nginx"},
            "",
        )
    if v == 1:
        return (
            "error_page",
            "We'll be back soon",
            (
                "<h1>We'll be back soon</h1><p>Sorry for the inconvenience. We're performing some "
                "maintenance at the moment.</p>"
            ),
            {},
            "",
        )
    if v == 2:
        return (
            "error_page",
            "503 Backend fetch failed",
            (
                "<h1>Error 503 Backend fetch failed</h1><p>Backend fetch failed</p><h3>Guru "
                f"Meditation:</h3><p>XID: {rng.randint(10**6, 10**8)}</p><hr><p>Varnish cache "
                "server</p>"
            ),
            {"via": "1.1 varnish (Varnish/7.4)"},
            "",
        )
    return "error_page", lang.maintenance, f"<h1>{_esc(lang.maintenance)}</h1>", {}, ""


def _other_bad(
    kind: str, v: int, lang: Lang, rng: random.Random, mega: bool
) -> tuple[str, frozenset[str], str, str, dict[str, str], str | None, str]:
    """(exact label, accepted labels, content type, text, headers, final url, note)."""
    html = "text/html"

    def site(title: str, main: str, **kw: Any) -> str:
        return _site(lang, rng, title, main, mega=mega, **kw)

    listing_n = 160 if mega else 24
    listing = f"<h1>{_esc(lang.nav[2])}</h1>" + _products(lang, rng, listing_n)
    if kind == "login_wall":
        form = (
            f'<form method="post" action="/account/login"><label>E-mail <input type="email" '
            f'name="email"></label><label>{_esc(lang.password)} <input type="password" '
            f'name="password"></label><button>{_esc(lang.sign_in)}</button></form>'
        )
        if v == 0:
            text = _doc(lang, f"{lang.sign_in} | Shop", f"<h1>{_esc(lang.sign_in)}</h1>{form}")
            return "login", frozenset({"login", "redirect"}), html, text, {}, None, "short form"
        if v == 1:
            text = site("Shop", f"<h1>{_esc(lang.sign_in)}</h1>{form}")
            return "login", frozenset({"login", "redirect"}), html, text, {}, None, "in the site"
        if v == 2:
            text = site(f"{lang.sign_in} | Shop", f"<h1>{_esc(lang.sign_in)}</h1>{form}")
            return (
                "login",
                frozenset({"login", "redirect"}),
                html,
                text,
                {},
                (f"{S}{HOST}/account/login?return_to=%2Fc%2Fwomen"),
                "redirect to the login path",
            )
        text = site(
            "Shop",
            f"<h1>{_esc(lang.sign_in)}</h1><p>{_esc(sentence(lang, rng, 9))}</p><form "
            f'method="post" action="/magic-link"><input type="email" name="email"><button>'
            f"{_esc(lang.sign_in)}</button></form>",
        )
        return "login", frozenset({"login", "redirect"}), html, text, {}, None, "no password"
    if kind == "consent_wall":
        accepted = frozenset({"consent", "redirect"})
        buttons = f"<button>{_esc(lang.accept)}</button><button>{_esc(lang.reject)}</button>"
        if v == 0:
            text = _doc(
                lang, "Shop",
                '<div id="consent"><h1>We value your privacy</h1><p>We and our partners store '
                "and access information on a device, such as unique IDs in cookies, to process "
                f"personal data.</p>{buttons}</div>" + _pad(4),
            )  # fmt: skip
            return "consent", accepted, html, text, {}, None, "wall, English markers"
        if v == 1:
            text = _doc(
                lang, "Shop",
                f'<div id="consent"><h1>{_esc(lang.cookie_bar)}</h1><p>'
                f"{_esc(paragraph(lang, rng, 2600))}</p>{buttons}</div>",
            )  # fmt: skip
            return "consent", accepted, html, text, {}, None, "wall with a long partner list"
        if v == 2:
            text = _doc(
                lang, "Shop", f'<div id="consent"><h1>{_esc(lang.cookie_bar)}</h1>{buttons}</div>'
            )
            return (
                "consent",
                accepted,
                html,
                text,
                {},
                (f"{S}consent.{HOST}/?continue=%2Fc%2Fwomen"),
                "redirect to a consent host",
            )
        text = _doc(
            lang, "Before you continue",
            "<h1>Before you continue to Shop</h1><p>We use cookies and data to deliver and "
            "maintain our services, track outages and protect against spam, fraud and abuse."
            f"</p><p>{_esc(paragraph(lang, rng, 500))}</p>{buttons}",
        )  # fmt: skip
        return "consent", accepted, html, text, {}, None, "wall without the stock phrases"
    if kind == "empty_list":
        accepted = frozenset({"empty"})
        head = f"<h1>{_esc(lang.nav[2])}</h1>"
        if v == 0:
            text = site(
                f"{lang.nav[2]} | Shop",
                f'{head}<p class="woocommerce-info">No products were found matching your '
                "selection.</p>",
            )
            return "empty", accepted, html, text, {}, None, "platform sentence"
        if v == 1:
            text = site(f"{lang.nav[2]} | Shop", f"{head}<p>{_esc(lang.no_results)}</p>")
            return "empty", accepted, html, text, {}, None, "sentence in the page's language"
        if v == 2:
            text = site(f"{lang.nav[2]} | Shop", f'{head}<ul class="products"></ul>')
            return "empty", accepted, html, text, {}, None, "grid with no item, no sentence"
        text = site(
            f"{lang.nav[2]} | Shop",
            f'{head}<p class="count">0 {_esc(lang.results)}</p><ul class="products"></ul>',
        )
        return "empty", accepted, html, text, {}, None, "a count of zero"
    if kind == "soft_404":
        accepted = frozenset({"error_page", "empty", "redirect"})
        if v == 0:
            text = site(
                "Page not found | Shop",
                "<h1>Page not found</h1><p>The page you are looking for does not exist.</p>",
            )
            return "error_page", accepted, html, text, {}, None, "title says so, English"
        if v == 1:
            text = site(
                f"{lang.not_found} | Shop",
                f"<h1>{_esc(lang.not_found)}</h1><p>{_esc(sentence(lang, rng, 10))}</p>",
            )
            return "error_page", accepted, html, text, {}, None, "title in the page's language"
        if v == 2:
            text = site(
                "Shop",
                "<h1>Sorry, we couldn't find that page</h1><p>Try the search or go back to the "
                "home page.</p>",
            )
            return "error_page", accepted, html, text, {}, None, "only the heading says so"
        text = site("Shop", listing)
        return "error_page", accepted, html, text, {}, f"{S}{HOST}/", "sent to the home page"
    if kind == "other_country":
        accepted = frozenset({"redirect"})
        if v == 0:
            text = site(f"{lang.nav[2]} | Shop", listing)
            return (
                "redirect",
                accepted,
                html,
                text,
                {},
                (f"{S}{HOST}/{lang.code}-xx/c/women?page=2"),
                "final URL in another locale path",
            )
        if v == 1:
            text = site(
                "Shop",
                "<h1>Sorry, this store is not available in your country</h1><p>We do not ship "
                "to your region yet. Visit our international site for local prices.</p>",
            )
            return (
                "block",
                frozenset({"block", "redirect"}),
                html,
                text,
                {},
                None,
                ("geo notice in the site's look"),
            )
        if v == 2:
            text = site(
                "Shop",
                "<h1>Choose your country or region</h1><ul>"
                + "".join(f'<li><a href="/{c}/">{c.upper()}</a></li>' for c in LANG_CODES)
                + "</ul>",
            )
            return (
                "redirect",
                accepted,
                html,
                text,
                {},
                (f"{S}{HOST}/country-selector?return=%2Fc%2Fwomen"),
                "country selector",
            )
        text = site(f"{lang.nav[2]} | Shop", listing)
        return (
            "redirect",
            accepted,
            html,
            text,
            {},
            (
                f"{S}{lang.code}.shop-global.test/c/women?page=2&currency={lang.currency}"
                if lang.code == "ja"
                else f"{S}{lang.code}.shop-global.test/c/women?page=2"
            ),
            "final URL on another host",
        )
    if kind == "half_page":
        accepted = frozenset({"error", "empty", "error_page"})
        whole = site(
            f"{lang.nav[2]} | Shop",
            listing + "<script>window.dataLayer=window.dataLayer||[];"
            + "dataLayer.push({event:'view_item_list'});" * 40 + "</script>",
        )  # fmt: skip
        raw = whole.encode("utf-8")
        if v == 0:
            cut = whole.rfind('<li class="product"', 0, len(whole) // 2) + 11
            return "error", accepted, html, whole[:cut], {}, None, "cut inside a tag"
        if v == 1:
            cut = whole.find("dataLayer.push") + 200
            return "error", accepted, html, whole[:cut], {}, None, "cut inside a script"
        if v == 2:
            cut = whole.rfind("</li>", 0, len(whole) // 2) + 5
            return "error", accepted, html, whole[:cut], {}, None, "cut between two items"
        cut = whole.rfind("</li>", 0, len(whole) // 2) + 5
        return (
            "error",
            accepted,
            html,
            whole[:cut],
            {"content-length": str(len(raw))},
            None,
            ("cut between two items, Content-Length of the whole page"),
        )
    if kind == "stale_cache":
        accepted = ANY_BAD
        text = site(f"{lang.nav[2]} | Shop", listing)
        if v == 0:
            headers = {"age": "93600", "x-cache": "HIT", "cache-control": "max-age=300"}
            return "error_page", accepted, html, text, headers, None, "Age of 26 hours"
        if v == 1:
            headers = {"warning": '110 - "Response is Stale"', "cf-cache-status": "STALE",
                       "age": "90000"}  # fmt: skip
            return "error_page", accepted, html, text, headers, None, "the cache says stale"
        if v == 2:
            headers = {"date": "Tue, 22 Dec 2026 06:00:00 GMT",
                       "last-modified": "Mon, 21 Dec 2026 23:00:00 GMT"}  # fmt: skip
            return "error_page", accepted, html, text, headers, None, "Date header of yesterday"
        text = site(
            f"{lang.nav[2]} | Shop",
            '<div class="snapshot-banner">This page is currently offline. You are viewing a '
            "cached snapshot of the page from yesterday.</div>" + listing,
        )
        return "error_page", accepted, html, text, {}, None, "snapshot banner in the page"
    if kind == "json_error":
        accepted = ANY_BAD
        payload: Any = [
            {"error": "Forbidden", "message": "Access denied"},
            {"errors": [{"message": "Rate limit exceeded", "extensions": {"code": "THROTTLED"}}],
             "data": None},
            {"success": False, "code": 429, "message": "Too many requests"},
            {"status": "error", "message": "Internal server error", "data": []},
        ][v]  # fmt: skip
        label = ["block", "rate_limit", "rate_limit", "error_page"][v]
        return (
            label,
            accepted,
            "application/json",
            json.dumps(payload),
            {},
            None,
            ("error object with status 200"),
        )
    # json_empty: a listing API that should have rows
    payload = [
        {"products": [], "total": 0, "page": 2},
        [],
        {"data": {"items": []}, "paging": {"total": 0}},
        {},
    ][v]
    return (
        "empty",
        frozenset({"empty"}),
        "application/json",
        json.dumps(payload),
        {},
        None,
        ("a listing API with no rows"),
    )


def _country_move(v: int, lang: Lang, rng: random.Random) -> tuple[str, str, str]:
    """(request URL, final URL, note) of an answer that came from another country's pages."""
    here, there = ("en", lang.code) if lang.code != "en" else ("en", "fr")
    way = rng.choice(["named", "named", "unnamed"])
    if v == 0:
        if way == "unnamed":
            return (
                f"{S}{HOST}/c/women?page=2",
                f"{S}{HOST}/{there}-xx/c/women?page=2",
                "a locale path added to a URL that named none",
            )
        if rng.random() < 0.5:
            other = lang.currency if lang.currency != "USD" else "CAD"
            return (
                f"{S}{HOST}/c/women?page=2&currency=USD",
                f"{S}{HOST}/c/women?page=2&currency={other}",
                "final URL with another currency",
            )
        return (
            f"{S}{HOST}/{here}-us/c/women?page=2",
            f"{S}{HOST}/{there}-xx/c/women?page=2",
            "final URL in another locale path",
        )
    if way == "unnamed":
        return (
            f"{S}{HOST}/c/women?page=2",
            f"{S}{there}.shop-global.test/c/women?page=2",
            "final URL on another site",
        )
    return (
        f"{S}{here}.{HOST}/c/women?page=2",
        f"{S}{there}.{HOST}/c/women?page=2",
        "final URL on another country's host",
    )


def build_bad(case: Mapping[str, Any], index: int) -> PageCase:
    """A page with a known problem, from one combination of the bad factors."""
    rng = _rng("bad", index)
    lang = LANGS[case["lang"]]
    kind, v = case["kind"], int(case["variant"])
    mega = case["skin"] == "megasite"
    url = f"{S}{HOST}/c/women?page=2"
    final_url: str | None = None
    note = ""
    if kind in OTHER_BAD_KINDS:
        label, accept, ctype, text, extra, final_url, note = _other_bad(kind, v, lang, rng, mega)
        if kind in _JSON_KINDS:
            url = f"{S}{HOST}/api/v2/products?page=2"
        if kind == "other_country" and v in (0, 3):
            url, final_url, note = _country_move(v, lang, rng)
    else:
        label, title, inner, extra, head = _refusal(kind, v, lang, rng)
        accept = REFUSED | {label}
        skin = case["skin"]
        if skin in ("site", "megasite"):
            text = _site(lang, rng, title or "Shop", inner, mega=mega, head=head)
        else:
            pad = _pad(70 if v == 3 else 5) if skin == "padded" else ""
            text = _doc(lang, title, inner, head=head + pad)
        ctype = "text/html"
        if case["ctype"] == "plain":
            ctype = "text/plain"
    body, charset = _encode(text, lang, case["encoding"])
    headers: dict[str, str] = {}
    if not (kind in REFUSAL_KINDS and case["ctype"] == "missing"):
        declared = f"; charset={charset}" if charset and case["encoding"] != "undeclared" else ""
        headers["content-type"] = ctype + declared
    headers.update(extra)
    if case["status"] == 429 and "retry-after" not in headers and rng.random() < 0.5:
        headers["retry-after"] = "60"
    return PageCase(
        id=f"bad-{index:04d}",
        kind=kind,
        truth=label,
        accept=frozenset(accept),
        url=url,
        final_url=final_url,
        status=int(case["status"]),
        headers=headers,
        body=body,
        factors=dict(case),
        note=note,
    )


def bad_combos(seed: int = SEED) -> list[dict[str, Any]]:
    """The factor combinations of the bad pages (``REPLICATES`` all-pairs sets)."""
    out: list[dict[str, Any]] = []
    for rep in range(REPLICATES):
        out += all_pairs(BAD_FACTORS, seed=seed + 1 + 100 * rep, valid=_bad_valid)
    return out


def bad_cases(seed: int = SEED) -> list[PageCase]:
    """Every bad page: all pairs of the bad factors, ``REPLICATES`` times."""
    return [build_bad(c, i) for i, c in enumerate(bad_combos(seed))]


def all_cases(seed: int = SEED) -> list[PageCase]:
    """Good pages, then bad pages."""
    return good_cases(seed) + bad_cases(seed)
