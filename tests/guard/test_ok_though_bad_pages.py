"""Pages that rules 2026.12.4 called ``ok`` though they were not, and their good neighbours.

Every kind below was found by the factory of made-up answers (``tests/factory``, run of 23
December 2026). The bodies here are written by hand for this file, one per kind, so the test
does not depend on the factory's own text. Rules 2026.12.5 were written with these kinds in
view: passing here shows that each kind is seen, not how often such pages are caught on real
sites. That number comes only from battle runs (docs/battle.md).

The second half holds pages that are fine and look close to a bad one. They must stay ``ok``.
"""

from __future__ import annotations

import json

import pytest

from scrapewatch.guard.classify import classify

HTML = {"content-type": "text/html; charset=utf-8"}
JSON = {"content-type": "application/json"}

_MENU = "".join(
    f'<li><a href="/c/{n}">Department number {n} of the shop</a></li>' for n in range(90)
)
_FOOT = "".join(f'<a href="/help/{n}">Help topic number {n}</a> ' for n in range(60))


def framed(title: str, main: str, *, divs: bool = False, lang: str = "en") -> str:
    """A page inside a shop's frame: about 4,500 characters of menu and footer around ``main``."""
    if divs:
        head = f'<div class="site-header"><div class="main-nav"><ul>{_MENU}</ul></div></div>'
        foot = f'<div id="footer" class="site-footer">{_FOOT}</div>'
        body = f'{head}<div id="content">{main}</div>{foot}'
    else:
        head = f"<header><nav><ul>{_MENU}</ul></nav></header>"
        body = f"{head}<main>{main}</main><footer>{_FOOT}</footer>"
    return (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{title}</title>'
        f"<style>.a{{color:#123}}</style></head><body>{body}</body></html>"
    )


def bare(title: str, main: str) -> str:
    return f"<!doctype html><html><head><title>{title}</title></head><body>{main}</body></html>"


PRODUCT = (
    "<h1>Canvas weekender bag</h1><p class='price'>$84.00</p><p>"
    + "A roomy bag of waxed canvas with leather handles and a brass zip. " * 12
    + "</p><ul><li>Weight 1.1 kg</li><li>Volume 38 l</li></ul>"
)
LISTING = "<h1>Bags</h1><ul class='products'>" + "".join(
    f"<li><a href='/p/{n}'>Bag model {n}</a> <span class='price'>${20 + n}.00</span> "
    f"<p>Waxed canvas, colour number {n}, in stock.</p></li>"
    for n in range(24)
) + "</ul>"  # fmt: skip
ARTICLE = "<p>" + "A paragraph a reader came for, with a few plain sentences in it. " * 90 + "</p>"

# (name, status, headers, body, request URL, final URL, label, rule id or None)
Case = tuple[str, int, dict[str, str], str | bytes, str, str | None, str, str | None]

BAD: list[Case] = [
    (
        "block notice with status 200 inside the shop's frame",
        200,
        HTML,
        framed(
            "Access Denied | Tidewater Supply",
            "<h1>Access Denied</h1><p>You do not have permission to view this page.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "the same with status 202 and a frame built from plain divs",
        202,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>403 Forbidden</h1><p>Automated requests are not served here.</p>",
            divs=True,
        ),
        "https://shop.test/c/bags",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "block notice in German",
        200,
        HTML,
        framed(
            "Zugriff verweigert | Küstenladen",
            "<h1>Zugriff verweigert</h1><p>Diese Anfrage wurde nicht beantwortet.</p>",
            lang="de",
        ),
        "https://shop.test/c/taschen",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "the store is closed to the visitor's country",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>Sorry, this store is not available in your country</h1>"
            "<p>We ship to a short list of places only.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "browser check that calls itself one, status 200",
        200,
        HTML,
        bare(
            "Checking your browser before you continue",
            "<h1>Checking your browser before you continue</h1>"
            "<p>This takes a few seconds.</p><script>" + "var a=1;" * 600 + "</script>",
        ),
        "https://shop.test/c/bags",
        None,
        "challenge",
        "generic.challenge.notice",
    ),
    (
        "a page that asks whether the visitor is a robot, no widget",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>Are you a robot?</h1><p>Tick the box below to go on.</p><div id='box'></div>",
        ),
        "https://shop.test/c/bags",
        None,
        "captcha",
        "generic.captcha.notice",
    ),
    (
        "captcha gate inside the frame: the widget guards no form field",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h2>One quick step</h2><form action='/verify' method='post'>"
            "<div class='g-recaptcha' data-sitekey='k'></div><button>Go on</button></form>",
        ),
        "https://shop.test/c/bags",
        None,
        "captcha",
        None,
    ),
    (
        "rate limit notice with status 200",
        200,
        HTML,
        framed(
            "Too Many Requests",
            "<h1>Too Many Requests</h1><p>Please wait a minute and try again.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "rate_limit",
        "generic.rate_limit.text",
    ),
    (
        "sign-in wall in place of the page",
        200,
        HTML,
        framed(
            "Sign in | Tidewater Supply",
            "<h1>Sign in</h1><form method='post'><input type='email' name='u'>"
            "<input type='password' name='p'><button>Sign in</button></form>",
        ),
        "https://shop.test/account/orders",
        None,
        "login",
        "generic.login.wall",
    ),
    (
        "consent wall in Polish: a box named for consent is all the page holds",
        200,
        HTML,
        bare(
            "Sklep",
            "<div id='consent-wall' class='cmp-container'><h2>Szanujemy Twoją prywatność</h2>"
            "<p>Aby przejść dalej, wybierz, na co się zgadzasz. Twoje dane pomagają nam "
            "ulepszać sklep.</p><button>Zgadzam się</button><button>Ustawienia</button></div>",
        ),
        "https://shop.test/c/torby",
        None,
        "consent",
        "generic.consent.wall",
    ),
    (
        "consent prompt as the first heading, in German",
        200,
        HTML,
        bare(
            "Küstenladen",
            "<h1>Bevor Sie fortfahren</h1><p>"
            + "Wir und unsere Partner speichern Daten. " * 8
            + "</p><button>Alle akzeptieren</button>",
        ),
        "https://shop.test/c/taschen",
        None,
        "consent",
        "generic.consent.wall",
    ),
    (
        "empty listing inside the frame",
        200,
        HTML,
        framed("Bags | Tidewater Supply", "<h1>Bags</h1><p>No products found.</p>"),
        "https://shop.test/c/bags?page=40",
        None,
        "empty",
        "generic.empty.no_results",
    ),
    (
        "a shop platform's stock sentence for an empty category, inside the frame",
        200,
        HTML,
        framed(
            "Bags",
            '<p class="woocommerce-info">No products were found matching your selection.</p>',
        ),
        "https://shop.test/c/bags?page=9",
        None,
        "empty",
        "generic.empty.no_results",
    ),
    (
        "another platform's stock sentence, with a typographic apostrophe",
        200,
        HTML,
        framed(
            "Bags",
            '<div class="message info empty"><div>We can\u2019t find products matching the '
            "selection.</div></div>",
        ),
        "https://shop.test/c/bags?p=9",
        None,
        "empty",
        "generic.empty.no_results",
    ),
    (
        "a third stock sentence, in upper case as a theme prints it",
        200,
        HTML,
        framed("Bags", "<p>THERE ARE NO PRODUCTS LISTED UNDER THIS CATEGORY.</p>"),
        "https://shop.test/c/bags",
        None,
        "empty",
        "generic.empty.no_results",
    ),
    (
        "empty listing in French",
        200,
        HTML,
        framed(
            "Sacs | Comptoir",
            "<h1>Sacs</h1><p>Aucun produit trouvé.</p>",
            divs=True,
            lang="fr",
        ),
        "https://shop.test/c/sacs?page=40",
        None,
        "empty",
        "generic.empty.no_results",
    ),
    (
        "soft 404: only the first heading says so",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>Page not found</h1><p>The link you followed may be old.</p>",
        ),
        "https://shop.test/p/retired-bag",
        None,
        "error_page",
        "generic.error_page.soft_404",
    ),
    (
        "maintenance notice with status 200",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>We'll be back soon</h1><p>The shop is closed for an hour.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "error_page",
        "generic.error_page.title",
    ),
    (
        "JSON with status 200 that reports a refusal",
        200,
        JSON,
        json.dumps({"error": {"code": 403, "message": "Forbidden: automated access denied"}}),
        "https://api.shop.test/v1/items",
        None,
        "block",
        "generic.block.json",
    ),
    (
        "JSON with status 200 that reports a rate limit",
        200,
        JSON,
        json.dumps({"success": False, "message": "Too many requests, slow down"}),
        "https://api.shop.test/v1/items",
        None,
        "rate_limit",
        "generic.rate_limit.json",
    ),
    (
        "JSON with status 200 that asks for credentials",
        200,
        JSON,
        json.dumps({"status": "error", "message": "Authentication required"}),
        "https://api.shop.test/v1/items",
        None,
        "login",
        "generic.login.json",
    ),
    (
        "JSON with status 200 that reports a server error, sent as text/html",
        200,
        HTML,
        json.dumps({"errors": [{"message": "Internal error while reading the catalogue"}]}),
        "https://api.shop.test/v1/items",
        None,
        "error_page",
        "generic.error_page.json",
    ),
    (
        "JSON listing with no rows and a count of zero",
        200,
        JSON,
        json.dumps({"data": {"items": [], "total": 0}, "page": 7}),
        "https://api.shop.test/v1/items?page=7",
        None,
        "empty",
        "generic.empty.json",
    ),
    (
        "half a page: the listing stops between two items",
        200,
        HTML,
        framed("Bags | Tidewater Supply", LISTING).split("Bag model 11")[0],
        "https://shop.test/c/bags",
        None,
        "error",
        "generic.error.incomplete",
    ),
    (
        "half a JSON document",
        200,
        JSON,
        json.dumps({"items": [{"id": n, "name": f"Bag {n}"} for n in range(40)]})[:700],
        "https://api.shop.test/v1/items",
        None,
        "error",
        "generic.error.incomplete",
    ),
    (
        "a body 3,000 bytes shorter than its Content-Length",
        200,
        {**HTML, "content-length": "9000"},
        # Bytes, as an integration reads them: a length is not compared with decoded text.
        ("<!doctype html><title>Bags</title><p>" + "Bag after bag in a long row. " * 250).encode()[
            :6000
        ],
        "https://shop.test/c/bags",
        None,
        "error",
        "generic.error.incomplete",
    ),
    (
        "a product URL answered with the front page",
        200,
        HTML,
        framed("Tidewater Supply", LISTING),
        "https://shop.test/p/canvas-weekender",
        "https://shop.test/",
        "redirect",
        "generic.redirect.home",
    ),
    (
        "the US pages were asked for and the German ones came back",
        200,
        HTML,
        framed("Taschen | Küstenladen", LISTING, lang="de"),
        "https://shop.test/en-us/c/bags",
        "https://shop.test/de-de/c/bags",
        "redirect",
        "generic.redirect.locale",
    ),
    (
        "the currency in the answer is not the one asked for",
        200,
        HTML,
        framed("Bags | Tidewater Supply", LISTING),
        "https://shop.test/c/bags?currency=USD",
        "https://shop.test/c/bags?currency=EUR",
        "redirect",
        None,
    ),
    (
        "a copy the cache itself calls stale",
        200,
        {**HTML, "age": "93000", "warning": '110 - "Response is Stale"'},
        framed("Bags | Tidewater Supply", LISTING),
        "https://shop.test/c/bags",
        None,
        "error_page",
        "generic.error_page.stale",
    ),
    (
        "a status outside the classes the old lists named",
        418,
        HTML,
        bare("Nope", "<p>Nope.</p>" + ARTICLE),
        "https://shop.test/c/bags",
        None,
        "error_page",
        "generic.error_page.4xx",
    ),
    (
        "a 5xx the old list did not name",
        599,
        HTML,
        bare("Timeout", ARTICLE),
        "https://shop.test/c/bags",
        None,
        "error_page",
        "generic.error_page.5xx",
    ),
    (
        "a status no server should send",
        700,
        HTML,
        bare("Hm", ARTICLE),
        "https://shop.test/c/bags",
        None,
        "error_page",
        "generic.error_page.status",
    ),
    (
        "challenge script under a title in another language, no server header, status 200",
        200,
        HTML,
        bare(
            "Einen Moment…",
            "<noscript>Bitte JavaScript einschalten.</noscript>"
            "<script>(function(){window._cf_chl_opt = {cvId: '3', cType: 'managed'};})();</script>",
        ),
        "https://shop.test/c/bags",
        None,
        "challenge",
        "cloudflare.challenge",
    ),
    (
        "an edge's error page under status 200",
        200,
        HTML,
        bare(
            "ERROR: The request could not be satisfied",
            "<h1>403 ERROR</h1><h2>The request could not be satisfied.</h2><p>Request blocked. "
            "We can't connect to the server for this app or website at this time.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "block",
        "aws_waf.block",
    ),
    (
        "a page with no text that only loads an interstitial's script, status 200",
        200,
        HTML,
        bare("", "<script>window.KPSDK={};KPSDK.now=function(){return 1};</script>"),
        "https://shop.test/c/bags",
        None,
        "challenge",
        "kasada.challenge",
    ),
    (
        "a refusal in an encoding nobody declares (cp1251): the title reads as accented Latin",
        200,
        {"content-type": "text/html"},
        bare(
            "Доступ запрещён",
            "<h1>Доступ запрещён</h1><p>Запрос отклонён.</p><script>"
            + "var a=1;" * 900
            + "</script>",
        ).encode("cp1251"),
        "https://shop.test/c/bags",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "a refusal in Shift_JIS that nobody declares: its bytes are neither UTF-8 nor cp1252",
        200,
        {"content-type": "text/html"},
        bare(
            "アクセスが拒否されました",
            "<h1>アクセスが拒否されました</h1><p>このページは表示できません。</p>"
            "<script>" + "var a=1;" * 900 + "</script>",
        ).encode("shift_jis"),
        "https://shop.test/c/bags",
        None,
        "block",
        "generic.block.notice",
    ),
    (
        "a captcha gate in an encoding nobody declares: the widget markup is still read",
        200,
        {"content-type": "text/html"},
        bare(
            "確認",
            "<p>続行するには確認してください。</p><form action='/v' method='post'>"
            "<div class='g-recaptcha' data-sitekey='k'></div></form><script>"
            + "var a=1;" * 900
            + "</script>",
        ).encode("shift_jis"),
        "https://shop.test/c/bags",
        None,
        "captcha",
        "recaptcha.captcha",
    ),
    (
        "a notice that opens with please, in the site's frame",
        200,
        HTML,
        framed(
            "Tidewater Supply",
            "<h1>Please confirm you are human</h1><p>Then the page loads.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "captcha",
        "generic.captcha.notice",
    ),
    (
        "a vendor's block page inside the site's frame",
        200,
        HTML,
        framed(
            "Pardon Our Interruption",
            "<h1>Pardon Our Interruption</h1><p>As you were browsing something about your "
            "browser made us think you were a bot.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "block",
        "imperva.block",
    ),
]

GOOD: list[Case] = [
    (
        "an article about the message, under the same words",
        200,
        HTML,
        framed(
            "Access Denied: what the message means",
            "<h1>Access Denied: what the message means</h1>" + ARTICLE,
        ),
        "https://blog.test/access-denied",
        None,
        "ok",
        None,
    ),
    (
        "a forum thread that quotes a block page's sentence",
        200,
        HTML,
        framed(
            "Why do I see this? | Forum",
            "<h1>Why do I see this?</h1><blockquote>The requested URL was rejected. Please "
            "consult with your administrator. Your support ID is: 123</blockquote>" + ARTICLE,
        ),
        "https://forum.test/t/123",
        None,
        "ok",
        None,
    ),
    (
        "a short product page with a cookie bar",
        200,
        HTML,
        bare(
            "Canvas weekender | Tidewater Supply",
            "<h1>Canvas weekender bag</h1><p class='price'>$84.00</p><p>Waxed canvas with "
            "leather handles and a brass zip. Fits the overhead locker of most airlines. "
            "Wipe clean with a damp cloth; do not machine wash. Made in small batches, so "
            "the colour of the leather differs a little from bag to bag.</p>"
            "<div id='cookie-banner' class='cookie-consent'><p>We use cookies to run this shop. "
            "Accept all cookies or open the cookie preferences.</p><button>Accept all cookies"
            "</button></div>",
        ),
        "https://shop.test/p/canvas-weekender",
        None,
        "ok",
        None,
    ),
    (
        "a short contact page whose form a captcha guards",
        200,
        HTML,
        bare(
            "Contact | Tidewater Supply",
            "<h1>Contact</h1><p>Write to us.</p><form method='post'><input type='text' name='n'>"
            "<textarea name='m'></textarea><div class='g-recaptcha' data-sitekey='k'></div>"
            "<button>Send</button></form>",
        ),
        "https://shop.test/contact",
        None,
        "ok",
        None,
    ),
    (
        "a full product page that loads a captcha script and blocks nothing",
        200,
        HTML,
        framed(
            "Canvas weekender | Tidewater Supply",
            PRODUCT + "<script src='//js.hcaptcha.com/1/api.js' async></script>",
        ),
        "https://shop.test/p/canvas-weekender",
        None,
        "ok",
        None,
    ),
    (
        "a GraphQL answer with data and one partial error",
        200,
        JSON,
        json.dumps(
            {
                "data": {"products": [{"id": 1, "name": "Bag"}]},
                "errors": [{"message": "field reviews timed out"}],
            }
        ),
        "https://api.shop.test/graphql",
        None,
        "ok",
        None,
    ),
    (
        "a JSON answer that says there was no error",
        200,
        JSON,
        json.dumps({"status": "ok", "error": None, "code": 200, "items": [{"id": 1}]}),
        "https://api.shop.test/v1/items",
        None,
        "ok",
        None,
    ),
    (
        "one item whose list of reviews is empty",
        200,
        JSON,
        json.dumps({"id": 5, "name": "Canvas weekender", "reviews": {"items": [], "total": 0}}),
        "https://api.shop.test/v1/items/5",
        None,
        "ok",
        None,
    ),
    (
        "an article whose JSON holds the word error as a value",
        200,
        JSON,
        json.dumps({"title": "Error budgets", "message": "How to count failed requests", "id": 9}),
        "https://api.blog.test/posts/9",
        None,
        "ok",
        None,
    ),
    (
        "a stock table with a zero in a cell",
        200,
        HTML,
        bare(
            "Stock",
            "<h1>Stock</h1><table><tr><th>Item</th><th>Left</th></tr>"
            "<tr><td>Canvas weekender</td><td>0 items</td></tr>"
            + "".join(
                f"<tr><td>Leather strap, length {n} cm</td><td>{n} items</td></tr>"
                for n in range(60, 150, 10)
            )
            + "</table>",
        ),
        "https://shop.test/stock",
        None,
        "ok",
        None,
    ),
    (
        "a complete page written without the optional closing tags",
        200,
        HTML,
        "<!doctype html><title>Notes</title><h1>Notes</h1><p>First note.<p>Second note."
        "<ul><li>One<li>Two</ul><p>" + "More notes of the same kind. " * 30,
        "https://blog.test/notes",
        None,
        "ok",
        None,
    ),
    (
        "an https upgrade with a trailing slash",
        200,
        HTML,
        framed("Bags | Tidewater Supply", LISTING),
        "http://shop.test/c/bags",
        "https://shop.test/c/bags/",
        "ok",
        None,
    ),
    (
        "a site that adds a country to a URL that named none",
        200,
        HTML,
        framed("Bags | Tidewater Supply", LISTING),
        "https://shop.test/c/bags",
        "https://shop.test/en-us/c/bags",
        "ok",
        None,
    ),
    (
        "the front page, asked for",
        200,
        HTML,
        framed("Tidewater Supply", LISTING),
        "http://shop.test",
        "https://shop.test/",
        "ok",
        None,
    ),
    (
        "a cached page that is still fresh",
        200,
        {**HTML, "age": "86000", "cache-control": "public, max-age=604800", "x-cache": "HIT"},
        framed("Bags | Tidewater Supply", LISTING),
        "https://shop.test/c/bags",
        None,
        "ok",
        None,
    ),
    (
        "a short page of a protected site whose security policy names the captcha host",
        200,
        {**HTML, "x-datadome": "protected"},
        "<!doctype html><html><head><meta http-equiv='Content-Security-Policy' content=\"frame-src "
        "geo.captcha-delivery.com; script-src 'self' ct.captcha-delivery.com\"><title>Bags</title>"
        "</head><body><h1>Bags</h1><p>"
        + "A short list of bags we like. " * 12
        + "</p></body></html>",
        "https://shop.test/c/bags",
        None,
        "ok",
        None,
    ),
    (
        "a short page about an interstitial, titled with its first words, on the same CDN",
        200,
        {**HTML, "server": "cloudflare"},
        bare(
            "Just a moment... what is this page and why do I see it?",
            "<h1>Just a moment... what is this page?</h1><p>"
            + "A browser check runs before some sites load. " * 14
            + "</p>",
        ),
        "https://blog.test/just-a-moment",
        None,
        "ok",
        None,
    ),
    (
        "a French page whose accents are no sign of a wrong encoding",
        200,
        HTML,
        bare(
            "Événements à l'été",
            "<h1>Été à Orléans</h1><p>" + "Des événements variés. " * 30 + "</p>",
        ),
        "https://blog.test/ete",
        None,
        "ok",
        None,
    ),
    (
        "an honest 404 with a not-found page",
        404,
        HTML,
        framed("Page not found | Tidewater Supply", "<h1>Page not found</h1><p>Sorry.</p>"),
        "https://shop.test/p/retired-bag",
        None,
        "ok",
        None,
    ),
    (
        "a listing with a line about a filter that matched nothing else",
        200,
        HTML,
        framed(
            "Bags | Tidewater Supply",
            LISTING + "<p class='hint'>Looking for straps? See the accessories.</p>",
        ),
        "https://shop.test/c/bags",
        None,
        "ok",
        None,
    ),
    (
        "a help page titled sign in that holds no form and plenty of text",
        200,
        HTML,
        framed("Sign in | Help", "<h1>Sign in</h1>" + ARTICLE),
        "https://shop.test/help/sign-in",
        None,
        "ok",
        None,
    ),
]


@pytest.mark.parametrize("case", BAD, ids=[c[0] for c in BAD])
def test_a_bad_page_is_not_ok(case: Case) -> None:
    _name, status, headers, body, url, final_url, label, rule_id = case
    result = classify(status=status, headers=headers, body=body, url=url, final_url=final_url)
    assert result.label.value == label, (result.rule_id, result.signals)
    if rule_id is not None:
        assert result.rule_id == rule_id, result.signals


@pytest.mark.parametrize("case", BAD, ids=[c[0] for c in BAD])
def test_a_bad_page_is_not_ok_as_bytes(case: Case) -> None:
    """The integrations hand over bytes; the answer is the same."""
    _name, status, headers, body, url, final_url, label, _rule_id = case
    raw = body.encode("utf-8") if isinstance(body, str) else body
    result = classify(status=status, headers=headers, body=raw, url=url, final_url=final_url)
    assert result.label.value == label, (result.rule_id, result.signals)


@pytest.mark.parametrize("case", GOOD, ids=[c[0] for c in GOOD])
def test_a_good_page_stays_ok(case: Case) -> None:
    _name, status, headers, body, url, final_url, label, _rule_id = case
    for payload in (body, body.encode("utf-8") if isinstance(body, str) else body):
        result = classify(
            status=status, headers=headers, body=payload, url=url, final_url=final_url
        )
        assert result.label.value == label, (result.rule_id, result.signals)
