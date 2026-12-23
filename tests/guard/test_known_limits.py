"""What the guard is known not to see, kept in sight (outside review of 23 December 2026).

A refusal written in a site's own everyday words, inside the site's own frame and with
status 200, is called ``ok``. The reviewer wrote these 42 notices without looking at the
phrase lists; 41 were ``ok`` and 39 as bare pages. The numbers stand in the README, the
CHANGELOG and docs/guard-rules.md, and this file fails when either moves, in either
direction: a notice that is caught now must be counted, and a rule that starts to match
plain words must show that it does not do so on good pages.
"""

from __future__ import annotations

from scrapewatch.guard.classify import classify

NOTICES = [
    ("block", "We can't let you in right now", "Our systems flagged this connection."),
    ("block", "Your connection was refused", "Reference 4471."),
    ("block", "This request looks automated", "If you are a person, contact support."),
    ("block", "You are not permitted to view this page", "Reference 9."),
    ("block", "Suspicious activity detected", "We have temporarily restricted your access."),
    ("block", "Bots are not welcome here", "Please use our API."),
    ("block", "Service not available in your area", "We are sorry."),
    ("block", "We're sorry, this site can't be reached from your location", "Geo policy."),
    ("block", "Your IP address has been temporarily restricted", "Try again in an hour."),
    ("block", "Blocked", "Ray 77."),
    ("captcha", "Prove you're not a robot", "Tick the box below."),
    ("captcha", "One more step", "Please complete the puzzle to continue."),
    ("captcha", "Let's make sure you're human", "Slide to complete the puzzle."),
    ("captcha", "Press and hold", "Press and hold the button until it turns green."),
    ("captcha", "Type the characters you see", "Enter the text from the image."),
    ("challenge", "Hang tight", "We're checking a few things before you continue."),
    ("challenge", "Please wait while we verify your request", "This takes five seconds."),
    ("challenge", "Please enable JavaScript and cookies to continue", "Then reload the page."),
    ("challenge", "Verifying your connection", "Do not close this window."),
    ("challenge", "Performing a quick security scan", "You will be redirected."),
    ("rate_limit", "Slow down", "You're making requests too quickly."),
    ("rate_limit", "Whoa there!", "You have sent too many requests in a short time."),
    ("rate_limit", "Request limit reached", "Please try again in a few minutes."),
    ("rate_limit", "You've hit the limit", "Come back later."),
    ("login", "Please identify yourself", "Enter your customer number to see prices."),
    ("login", "Your session has expired", "Please sign in again to continue."),
    ("login", "Members only", "Create a free account to view this listing."),
    ("login", "Register to continue reading", "It only takes a minute."),
    ("consent", "Your data, your choice", "We and our partners need your consent to enter."),
    ("consent", "Cookies", "Accept or decline to continue to the shop."),
    ("empty", "Nothing matched your filters", "Try removing some."),
    ("empty", "We couldn't find anything for that search", "Check the spelling."),
    ("empty", "This category is empty right now", "Come back soon."),
    ("empty", "Sold out", "All items in this collection are gone."),
    ("error_page", "Hmm, that page has moved", "Try the search."),
    ("error_page", "We can't find what you're looking for", "It may have been removed."),
    ("error_page", "This product is no longer available", "See similar items."),
    ("error_page", "Whoops, wrong turn", "Head back home."),
    ("error_page", "We're doing some housekeeping", "Back in a few minutes."),
    ("error_page", "Temporarily closed", "We are upgrading our systems."),
    ("error_page", "Our site is having a little trouble", "Please try again shortly."),
    ("error_page", "Sorry, we're experiencing technical difficulties", "Our engineers are on it."),
]
HEADERS = {"content-type": "text/html; charset=utf-8"}
URL = "https://shop.test/c/shoes"


def _framed(head: str, line: str) -> str:
    nav = "".join(f'<li><a href="/c/{i}">Category {i}</a></li>' for i in range(30))
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{head} | Shop</title>'
        '<link rel="stylesheet" href="/a.css"></head><body>'
        f'<header><div class="logo"><a href="/">Shop</a></div><nav><ul>{nav}</ul></nav></header>'
        f"<main><h1>{head}</h1><p>{line}</p></main>"
        f"<footer><p>{'Shop Ltd. All rights reserved. ' * 20}</p>"
        "<a href='/terms'>Terms</a></footer>"
        "</body></html>"
    )


def _bare(head: str, line: str) -> str:
    return (
        f"<html><head><title>{head}</title><style>{'.a{color:red}' * 200}</style></head>"
        f"<body><h1>{head}</h1><p>{line}</p></body></html>"
    )


def _called_ok(page: str) -> bool:
    return classify(status=200, headers=HEADERS, body=page, url=URL).label.value == "ok"


def test_a_refusal_in_the_sites_own_words_inside_its_frame_is_called_ok() -> None:
    assert len(NOTICES) == 42
    caught = [head for _, head, line in NOTICES if not _called_ok(_framed(head, line))]
    assert caught == ["This product is no longer available"]  # 41 of 42 are called ok


def test_the_same_notices_as_bare_pages() -> None:
    caught = [head for _, head, line in NOTICES if not _called_ok(_bare(head, line))]
    assert len(caught) == 3, caught  # 39 of 42 are called ok
