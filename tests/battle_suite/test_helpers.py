"""Text helpers, the Terms screen, platform and edge detection of the battle."""

from __future__ import annotations

from battle.edge import edge_vendor
from battle.platforms import PLATFORMS, category_candidates, detect
from battle.terms import screen
from battle.text import count_items, item_ids, max_page, title_of, total_pages, visible_text

BASE = "https://shop.test/collections/all"
POLICY = "These terms apply to your use of this site. " * 20


def test_visible_text_and_title() -> None:
    body = (
        "<html><head><title> My  Shop </title><style>x{}</style></head>"
        "<body><p>Hi</p><script>a()</script><p>there</p></body></html>"
    )
    assert title_of(body) == "My Shop"
    assert visible_text(body) == "Hi\nthere"


def test_items_by_html_group_by_path_and_by_count() -> None:
    body = (
        '<a href="/products/a">A</a><a href="/products/a">A</a><a href="/products/b">B</a>'
        '<a href="https://shop.test/collections/x/products/c">C</a><a href="https://else.test/products/d">D</a>'
    )
    # an HTML pattern reads every link (the host is not checked); a path pattern same-host only
    assert count_items(body, BASE, PLATFORMS["shopify"].items) == 4
    assert count_items(body, BASE, PLATFORMS["shopify"].items, chrome={"a"}) == 3
    assert count_items(body, BASE, r"path:^/products/") == 2
    assert count_items("<article>1</article><article>2</article>", BASE, r"<article\b") == 2
    assert item_ids("<article></article>", BASE, r"<article\b") == {"#0"}


def test_page_numbers() -> None:
    paths = {"/collections/all?page=2", "/collections/all?page=12", "/collections/all?page=3&x=1"}
    assert max_page(paths, "/collections/all?page={n}") == 12
    assert max_page({"/shop/page/7/"}, "/shop/page/{n}/") == 7
    assert max_page({"/about"}, "/shop/page/{n}/") is None
    assert total_pages("<li>Page 1 of 50</li>") == 50
    assert total_pages("<p>no pager</p>") is None


def test_terms_screen_fails_closed() -> None:
    assert screen("<p>short</p>") == ("none_found", None)
    assert screen(f"<main>{POLICY}</main>") == ("no_ban", None)
    ban = f"<main>{POLICY}<p>You agree not to:</p><li>use any robot, spider or scraper</li></main>"
    assert screen(ban) == ("ban", "robot")
    assert screen(f"<main>{POLICY}<p>Automated means are not permitted.</p></main>")[0] == "ban"
    allowed = f"<main>{POLICY}<p>Crawlers are welcome to index this site.</p></main>"
    assert screen(allowed) == ("no_ban", None)


def test_platform_detection() -> None:
    assert detect('<script src="//cdn.shopify.com/s/x.js">', {}) == "shopify"
    assert detect('<link href="/wp-content/plugins/woocommerce/a.css">', {}) == "woocommerce"
    assert detect('<img src="https://cdn11.bigcommerce.com/s-abc/x.png">', {}) == "bigcommerce"
    assert (
        detect('<script type="text/x-magento-init">{"*": {"mage/cookies": {}}}</script>', {})
        == "magento"
    )
    assert detect("<p>plain</p>", {}) is None
    home = '<a href="/cart">Cart</a><a href="/shop-all/">Shop all</a><a href="/about-us/">About</a>'
    assert category_candidates(home, "https://shop.test/", "bigcommerce") == ["/shop-all/"]


def test_edge_vendor() -> None:
    assert edge_vendor({"server": "cloudflare", "cf-ray": "1"}, []) == "cloudflare"
    assert edge_vendor({"server": "AkamaiGHost"}, []) == "akamai"
    assert edge_vendor({}, ["_abck"]) == "akamai"
    assert edge_vendor({"x-datadome": "protected"}, []) == "datadome"
    assert edge_vendor({"via": "1.1 abc.cloudfront.net (CloudFront)"}, []) == "cloudfront"
    assert edge_vendor({"x-iinfo": "1"}, []) == "imperva"
    assert edge_vendor({}, ["_px3"]) == "human"
    assert edge_vendor({"server": "nginx"}, []) == "none"


def test_shared_pace_spaces_hosts_of_one_platform() -> None:
    import asyncio
    import time

    from battle.polite import HostPace

    async def go() -> list[float]:
        pace = HostPace(interval=0.2)
        pace.share("a.example", "platform:shopify")
        pace.share("b.example", "platform:shopify")
        assert pace.lock("a.example") is pace.lock("b.example")
        assert pace.lock("c.example") is not pace.lock("a.example")
        stamps = []
        for host in ("a.example", "b.example", "c.example"):
            async with pace.lock(host):
                await pace.wait(host)
                stamps.append(time.monotonic())
                pace.done(host)
        return stamps

    a, b, c = asyncio.run(go())
    assert b - a >= 0.19  # the second store of the platform waits for the first
    assert c - b < 0.15  # another host does not
