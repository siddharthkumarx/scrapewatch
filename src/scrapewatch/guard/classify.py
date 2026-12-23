"""Rule evaluation. Precedence and tie-breaking: docs/architecture.md "Response guard"."""

from __future__ import annotations

import functools
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlsplit

from scrapewatch.guard.features import (
    OWN_SEARCH_CHARS,
    READ_ON_FACTOR,
    Features,
    extract_features,
    measure_own_text,
    text_starts,
)
from scrapewatch.guard.rules import GuardRule, GuardRuleSet, Signal, bundled_rules, norm_phrase
from scrapewatch.models import GUARD_LABEL_PRECEDENCE, GuardLabel, GuardResult

_RANK = {label: i for i, label in enumerate(GUARD_LABEL_PRECEDENCE)}
# Signals computed from the body; none of them matches when the body was never read.
_BODY_SIGNALS = (
    "body_marker",
    "body_regex",
    "main_regex",
    "title_regex",
    "headline",
    "main_text_below",
    "captcha_guards_form",
    "consent_only",
    "json_error_regex",
    "json_empty",
    "cut_off",
    "empty_body",
    "size_below",
    "size_below_baseline_pct",
    "text_density_below",
    "text_length_below",
    "has_form_password",
    "has_captcha_widget",
)


def _fmt(value: float) -> str:
    return f"{value:g}"


def _place(url: str) -> tuple[str, int | None, str, str] | None:
    """Host, port, path without a trailing slash, and query: what a redirect can change.

    The scheme is left out (an http to https upgrade is no move), and so is a trailing slash.
    """
    try:
        u = urlsplit(url.strip())
        port = u.port
    except ValueError:
        return None
    if port in (80, 443):
        port = None
    return ((u.hostname or "").lower(), port, u.path.rstrip("/"), u.query)


def moved_away(request_url: str | None, final_url: str | None) -> bool:
    """True when the final URL is another place than the requested one (W-12, 11 Dec audit).

    Only a change of host, port, path (ignoring a trailing slash) or query counts.
    """
    if not final_url:
        return False
    if not request_url:
        return True
    a, b = _place(request_url), _place(final_url)
    return a is None or b is None or a != b


# What parts a title is made of: "Access Denied | Shop", "Shop - Page not found", "Error: 404".
_HEADLINE_SPLIT_RE = re.compile(
    r"\s+[-\u2013\u2014]+\s+|\s*[|\uff5c\u00bb\u00ab\u00b7\u2022]+\s*|[:\uff1a]\s+|\s*::\s*|_"
)


# "Please" at the start of a notice changes nothing: "Please verify you are human".
_POLITE = (
    "please ", "bitte ", "veuillez ", "merci de ", "por favor, ", "por favor ",
    "пожалуйста, ", "пожалуйста ", "कृपया ", "请", "請", "يرجى ", "الرجاء ",
)  # fmt: skip


@functools.lru_cache(maxsize=256)
def headline_parts(title: str | None, heading: str | None) -> frozenset[str]:
    """What a page calls itself: its title and first heading, whole and in their parts.

    A part that opens with "please" (in the languages of the bundled rules) is also given
    without it.
    """
    parts: set[str] = set()
    for text in (title, heading):
        if not text:
            continue
        for piece in (text, *_HEADLINE_SPLIT_RE.split(text)):
            norm = norm_phrase(piece)
            if norm:
                parts.add(norm)
                for polite in _POLITE:
                    if norm.startswith(polite) and len(norm) > len(polite):
                        parts.add(norm[len(polite) :].strip())
                        break
    return frozenset(parts)


_LOCALE_RE = re.compile(r"^[a-z]{2}(?:[-_][a-z]{2})?$", re.IGNORECASE)
_LOCALE_PARAMS = (
    "country", "region", "locale", "lang", "language", "currency", "curr", "market", "store",
)  # fmt: skip


def locale_changed(request_url: str | None, final_url: str | None) -> str | None:
    """How the final URL names another country, language or currency than the request did.

    Only a change counts: the request must name one itself, as the first part of its path
    (``/en-us/``), as the first label of its host (``us.``) or in its query (``currency=``),
    and the final URL another in the same place. A site that adds a country to a URL that
    had none is not judged: which country was wanted is not known.
    """
    if not request_url or not final_url:
        return None
    try:
        a, b = urlsplit(request_url.strip()), urlsplit(final_url.strip())
    except ValueError:
        return None
    seg_a, _, rest_a = a.path.lstrip("/").partition("/")
    seg_b, _, rest_b = b.path.lstrip("/").partition("/")
    if _LOCALE_RE.match(seg_a) and _LOCALE_RE.match(seg_b):
        one, two = seg_a.lower().replace("_", "-"), seg_b.lower().replace("_", "-")
        if one != two and (rest_a.rstrip("/") == rest_b.rstrip("/") or len(one) == len(two) == 5):
            return f"path /{one}/ became /{two}/"
    host_a, host_b = (a.hostname or "").lower(), (b.hostname or "").lower()
    first_a, _, tail_a = host_a.partition(".")
    first_b, _, tail_b = host_b.partition(".")
    same_site = first_a != first_b and tail_a == tail_b and tail_a.count(".") >= 1
    if same_site and _LOCALE_RE.match(first_a) and _LOCALE_RE.match(first_b):
        return f"host {first_a}. became {first_b}."
    query_a, query_b = parse_qs(a.query), parse_qs(b.query)
    for name in _LOCALE_PARAMS:
        if name in query_a and name in query_b:
            one, two = query_a[name][0].casefold(), query_b[name][0].casefold()
            if one != two:
                return f"{name}={one} became {name}={two}"
    return None


def _final_url(f: Features) -> str | None:
    """Where the answer came from: the final URL, or the target of a redirect nobody followed."""
    if f.final_url and f.final_url != f.request_url:
        return f.final_url
    return f.redirect_target or f.final_url


def _own_search(regex: str, own: str, f: Features, rules: GuardRuleSet) -> bool:
    """True when ``regex`` matches the page's own markup.

    A long page (one that was read on) is not searched tag end by tag end for a pattern of
    the shape "tag end, spaces, words": the words are tried where text follows a tag end, which are
    the only places such a pattern can match. The answer is the same; a page of 256 KiB of
    tags with nothing between them costs a dozen such patterns nothing.
    """
    if len(own) > OWN_SEARCH_CHARS:
        words = rules.after_tag(regex)
        if words is not None:
            if f.text_starts is None and not f.text_starts_many:
                f.text_starts = text_starts(own)
                f.text_starts_many = f.text_starts is None
            if f.text_starts is not None:
                return any(words.match(own, at) for at in f.text_starts)
    return rules.pattern(regex).search(own) is not None


def _signal(sig: Signal, f: Features, rules: GuardRuleSet, lower_window: str | None) -> str | None:
    """Description of the signal when it matches, else None."""
    if sig.status is not None:
        return f"status in {sig.status}" if f.status in sig.status else None
    if sig.status_between is not None:
        low, high = sig.status_between
        inside = f.status is not None and low <= f.status <= high
        return f"status {f.status} in {low}-{high}" if inside else None
    if sig.status_not is not None:
        other = f.status is not None and f.status not in sig.status_not
        return f"status {f.status} not in {sig.status_not}" if other else None
    if sig.locale_changed is not None:
        how = locale_changed(f.request_url, _final_url(f))
        if sig.locale_changed:
            return how
        return None if how else "same country and currency as requested"
    if sig.header is not None:
        name = sig.header.get("name", "").lower()
        value = f.headers.get(name)
        if value is None:
            return None
        if "regex" in sig.header:
            regex = sig.header["regex"]
            return f"header {name} ~ {regex}" if rules.pattern(regex).search(value) else None
        return f"header {name} present"
    if sig.cookie is not None:
        pat = rules.pattern(sig.cookie)
        return f"cookie ~ {sig.cookie}" if any(pat.search(c) for c in f.cookie_names) else None
    if not f.body_seen and any(getattr(sig, name) is not None for name in _BODY_SIGNALS):
        return None  # the body was never read: no evidence either way
    if sig.body_marker is not None:
        marker = sig.body_marker.lower()
        searched = f.scanned_markers is not None and marker in f.scanned_markers
        found = marker in f.markers or (
            not searched and lower_window is not None and marker in lower_window
        )
        return f"marker {marker}" if found else None
    if sig.headline is not None:
        exact, starts = rules.phrases(sig.headline)
        parts = headline_parts(f.title, f.heading)
        for reading in f.headline_alt:  # the title of a page in an encoding nobody declared
            parts = parts | headline_parts(reading, None)
        for part in sorted(parts):
            if part in exact or (starts and part.startswith(starts)):
                return f"page calls itself {part[:60]!r}"
        return None
    if sig.main_text_below is not None:
        if (f.decode_error and f.body_window is None) or f.window_truncated:
            return None
        measure_own_text(f)
        length = f.text_length if f.main_text_length is None else f.main_text_length
        if length < sig.main_text_below:
            return f"main text {length} < {sig.main_text_below}"
        return None
    if sig.consent_only is not None:
        measure_own_text(f)
        if f.consent_only == sig.consent_only:
            return "a consent box is all the page holds" if sig.consent_only else "not only consent"
        return None
    if sig.captcha_guards_form is not None:
        if f.captcha_guards_form == sig.captcha_guards_form:
            return "captcha guards a form" if sig.captcha_guards_form else "captcha guards no form"
        return None
    if sig.json_error_regex is not None:
        said = f.json_error
        if said is not None and rules.pattern(sig.json_error_regex).search(said):
            return f"JSON says {said[:60]!r}"
        return None
    if sig.json_empty is not None:
        if f.json_empty == sig.json_empty:
            return "JSON row list is empty" if sig.json_empty else "JSON holds rows"
        return None
    if sig.empty_body is not None:
        if f.empty_body == sig.empty_body:
            return "the body holds no byte" if sig.empty_body else "the body holds something"
        return None
    if sig.cut_off is not None:
        if f.cut_off == sig.cut_off:
            return "body stops before its end" if sig.cut_off else "body is complete"
        return None
    if sig.main_regex is not None:
        measure_own_text(f)
        own = f.body_window if f.main_window is None else f.main_window
        found = own is not None and _own_search(sig.main_regex, own, f, rules)
        return f"page text ~ {sig.main_regex}" if found else None
    if sig.body_regex is not None:
        hit = f.body_window is not None and rules.pattern(sig.body_regex).search(f.body_window)
        return f"body ~ {sig.body_regex}" if hit else None
    if sig.title_regex is not None:
        hit = f.title is not None and rules.pattern(sig.title_regex).search(f.title)
        return f"title ~ {sig.title_regex}" if hit else None
    if sig.final_url_regex is not None:
        # The keyword must be new: a page asked for at a login path is not sent away to one.
        pat = rules.pattern(sig.final_url_regex)
        final = _final_url(f)
        sent_away = (
            moved_away(f.request_url, final)
            and pat.search(final or "") is not None
            and not (f.request_url and pat.search(f.request_url))
        )
        return f"final url ~ {sig.final_url_regex}" if sent_away else None
    if sig.content_type is not None:
        want = sig.content_type.lower()
        ok = f.content_type is not None and f.content_type.startswith(want)
        # A body that opens like an HTML document is one, whatever its content type says.
        ok = ok or (f.sniffed_html and want == "text/html")
        return f"content-type {sig.content_type}*" if ok else None
    if sig.size_below is not None:
        return f"size {f.body_bytes} < {sig.size_below}" if f.body_bytes < sig.size_below else None
    if sig.size_below_baseline_pct is not None:
        base = f.baseline_p50_bytes
        if not base:
            return None
        limit = base * sig.size_below_baseline_pct / 100
        if f.body_bytes < limit:
            return f"size {f.body_bytes} < {sig.size_below_baseline_pct}% of baseline {base}"
        return None
    if sig.text_density_below is not None:
        # A window that could not be read was never measured: no evidence of little. (One
        # in an encoding nobody declared is read as Latin-1 and has a window.)
        if f.decode_error and f.body_window is None:
            return None
        if f.text_density < sig.text_density_below and not f.window_truncated:
            return f"text density {_fmt(f.text_density)} < {_fmt(sig.text_density_below)}"
        return None
    if sig.text_length_below is not None:
        if f.decode_error and f.body_window is None:
            return None
        if f.text_length < sig.text_length_below and not f.window_truncated:
            return f"text length {f.text_length} < {sig.text_length_below}"
        return None
    if sig.has_form_password is not None:
        if f.has_form_password == sig.has_form_password:
            return "password form" if sig.has_form_password else "no password form"
        return None
    if sig.has_captcha_widget is not None:
        if f.has_captcha_widget == sig.has_captcha_widget:
            return "captcha widget" if sig.has_captcha_widget else "no captcha widget"
        return None
    return None  # pragma: no cover - the loader rejects empty signals


def _little(sig: Signal) -> bool:
    """True for a signal that says "little text", which a cut window cannot answer."""
    return (
        sig.main_text_below is not None
        or sig.text_length_below is not None
        or sig.text_density_below is not None
    )


def _may_be_little(sig: Signal, f: Features) -> bool:
    """False when the cut window alone already holds more text than the signal allows."""
    if f.decode_error and f.body_window is None:
        return False
    if sig.text_length_below is not None:
        return f.text_length < sig.text_length_below
    if sig.main_text_below is not None:
        if f.text_length < sig.main_text_below:
            return True  # the page's own text is part of what it shows
        measure_own_text(f)
        length = f.text_length if f.main_text_length is None else f.main_text_length
        return length < sig.main_text_below
    return sig.text_density_below is not None and f.text_density < sig.text_density_below


def match_rule(
    rule: GuardRule,
    features: Features,
    rules: GuardRuleSet,
    lower_window: str | None = None,
    waiting: list[str] | None = None,
) -> list[str] | None:
    """Signals of the first matching group of a rule, or None when no group matches.

    ``waiting`` collects the id of a rule that matched in everything but the amount of text,
    on a window cut from a longer body: there "little text" is unknown, not false. It is
    false, as before, when the window alone already holds more text than the signal allows.
    """
    cut = waiting is not None and features.window_truncated
    for group in rule.any:
        found: list[str] = []
        unknown = False
        for sig in group.all:
            desc = _signal(sig, features, rules, lower_window)
            if desc is None:
                if cut and _little(sig) and _may_be_little(sig, features):
                    unknown = True
                    continue
                break
            found.append(desc)
        else:
            if not unknown:
                return found
            if waiting is not None:
                waiting.append(rule.id)
    return None


def classify_features(
    features: Features, rules: GuardRuleSet, waiting: list[str] | None = None
) -> GuardResult:
    """Evaluate every rule; pick by label precedence, then confidence, then rule order.

    ``waiting``: see :func:`match_rule`.
    """
    lower_window = features.body_window.lower() if features.body_window else None
    best: tuple[int, float, int] | None = None
    result: GuardResult | None = None
    for order, rule in enumerate(rules.rules):
        signals = match_rule(rule, features, rules, lower_window, waiting)
        if signals is None:
            continue
        key = (_RANK[rule.label], -rule.confidence, order)
        if best is None or key < best:
            best = key
            result = GuardResult(
                label=rule.label,
                vendor=rule.vendor,
                rule_id=rule.id,
                confidence=rule.confidence,
                signals=signals,
            )
    if result is not None:
        return result
    if features.transport_error or features.status is None:
        return GuardResult(label=GuardLabel.ERROR, signals=["transport error"])
    if features.decode_error:
        if features.binary_body:  # an image, a PDF: asked for as that, and nothing to read
            return GuardResult(signals=["binary body under its own content type: not read"])
        return GuardResult(label=GuardLabel.UNKNOWN, signals=["body could not be decoded"])
    return GuardResult()


def classify_body(
    rules: GuardRuleSet, *, window_bytes: int = 65536, **response: Any
) -> tuple[Features, GuardResult]:
    """Extract features and classify, with one longer look when a rule waits for it.

    Every "little text" signal is unknown on a window cut from a longer body, so a refusal
    with 60 KiB of script behind it was a block and the same page with 70 KiB was ok. When
    a cut window is called ok while a rule matched in everything but the amount of text,
    the page gets one longer look (``READ_ON_FACTOR`` windows), where that signal can speak.
    A page no rule waits for is read once, as before.

    ``response`` are the arguments of :func:`extract_features` (``status``, ``headers``,
    ``body`` and the rest).
    """
    features = extract_features(
        window_bytes=window_bytes, markers=rules.markers(), own_text=False, **response
    )
    waiting: list[str] = []
    result = classify_features(features, rules, waiting)
    if result.label == GuardLabel.OK and waiting and not features.read_on:
        features = extract_features(
            window_bytes=window_bytes * READ_ON_FACTOR,
            markers=rules.markers(),
            own_text=False,
            read_on=False,
            **response,
        )
        features.read_on = True
        result = classify_features(features, rules)
    return features, result


def classify(
    *,
    status: int | None,
    headers: Mapping[str, str],
    body: bytes | str | None = None,
    url: str | None = None,
    final_url: str | None = None,
    rules: GuardRuleSet | None = None,
    baseline_p50_bytes: int | None = None,
) -> GuardResult:
    """Convenience: extract features and classify with the bundled rules."""
    ruleset = rules if rules is not None else bundled_rules()
    _, result = classify_body(
        ruleset,
        status=status,
        headers=headers,
        body=body,
        request_url=url,
        final_url=final_url,
        baseline_p50_bytes=baseline_p50_bytes,
    )
    return result
