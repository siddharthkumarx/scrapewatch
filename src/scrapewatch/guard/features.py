"""Feature extraction: the only thing the guard (and fixtures) ever see of a response."""

from __future__ import annotations

import codecs
import html
import re
from collections.abc import Iterable, Mapping

from pydantic import BaseModel, ConfigDict, Field

from scrapewatch.guard.rules import bundled_markers
from scrapewatch.redact import cookie_names, redact_headers, redact_url

MARKER_SNIPPET_MAX = 200  # characters; fixtures may never hold more of a page than this
TITLE_MAX = 200

# Widget class names of the public CAPTCHA products (detection only).
CAPTCHA_WIDGET_MARKERS: tuple[str, ...] = ("g-recaptcha", "h-captcha", "cf-turnstile")
TEXT_TYPES: frozenset[str] = frozenset({"text/html", "application/xhtml+xml", "text/plain"})

# Every pattern below runs on a window of up to 64 KiB that a hostile server controls, so
# none may backtrack over the whole window from each of many start points: tag patterns
# stop at the next "<" or ">" ([^<>]), and the title is found with str.find, not a lazy
# ".*?" that rescans the rest of the window from every "<title>" (W-15 of the audit of
# 2026-12-11; tests/guard/test_features.py times the worst cases).
_TITLE_OPEN_RE = re.compile(r"<title\b[^<>]*>", re.IGNORECASE)
# Comments, scripts, styles, templates and the title; one the window cut before its closing
# tag is invisible up to the end of the window.
_INVISIBLE_RE = re.compile(
    r"<!--.*?(?:-->|\Z)|<(script|style|template|title)\b[^<>]*>.*?(?:</\1\s*>|\Z)",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^<>]*>")
_SPACE_RE = re.compile(r"\s+")
_PASSWORD_RE = re.compile(r"<input\b[^<>]*?\btype\s*=\s*[\"']?password\b", re.IGNORECASE)
_CHARSET_RE = re.compile(r"charset\s*=\s*[\"']?([\w.:-]+)", re.IGNORECASE)
# A charset declared in the page itself (<meta charset> or http-equiv), looked for in its
# first bytes as browsers do.
_META_CHARSET_RE = re.compile(
    rb"<meta\b[^>]{0,200}?charset\s*=\s*[\"']?([\w.:-]{1,40})", re.IGNORECASE
)
META_CHARSET_BYTES = 4096
# Encodings a page may declare: the WHATWG Encoding Standard's, by Python codec name. A
# charset outside the list (a codec such as hex, base64, rot13, zlib, punycode or
# unicode_escape) is ignored, and the window is decoded as UTF-8 or cp1252 instead (W-14).
PAGE_ENCODINGS: frozenset[str] = frozenset(
    {
        "utf-8", "utf-16", "utf-16-le", "utf-16-be", "ascii", "cp1252", "cp1250", "cp1251",
        "cp1253", "cp1254", "cp1255", "cp1256", "cp1257", "cp1258", "cp874", "cp866",
        "iso8859-1", "iso8859-2", "iso8859-3", "iso8859-4", "iso8859-5", "iso8859-6",
        "iso8859-7", "iso8859-8", "iso8859-10", "iso8859-13", "iso8859-14", "iso8859-15",
        "iso8859-16", "koi8-r", "koi8-u", "mac-roman", "mac-cyrillic", "shift_jis", "cp932",
        "euc_jp", "iso2022_jp", "euc_kr", "cp949", "gbk", "gb2312", "gb18030", "big5",
        "big5hkscs", "cp950", "tis-620",
    }
)  # fmt: skip
# WHATWG labels Python does not know by that name.
_ENCODING_ALIASES = {
    "windows-874": "cp874",
    "x-mac-cyrillic": "mac-cyrillic",
    "iso-8859-8-i": "iso8859-8",
    "x-sjis": "shift_jis",
}


class Features(BaseModel):
    """Features of one response. This is also the fixture format (tests/guard/fixtures)."""

    model_config = ConfigDict(extra="forbid")
    status: int | None = None
    headers: dict[str, str] = Field(default_factory=dict)  # lower-case names, redacted
    cookie_names: list[str] = Field(default_factory=list)
    final_url: str | None = None
    request_url: str | None = None
    content_type: str | None = None
    title: str | None = None
    body_bytes: int = 0
    text_length: int = 0
    text_density: float = 0.0  # visible text chars / body bytes, over the body window
    markers: list[str] = Field(default_factory=list)  # short lower-case snippets found in body
    has_form_password: bool = False
    has_captcha_widget: bool = False
    baseline_p50_bytes: int | None = None  # from history, for empty-shell detection
    decode_error: bool = False  # the body window could not be decoded as text
    transport_error: bool = False  # no response at all (timeout, DNS, TLS, reset)
    # False when the integration never saw the body (a streamed response closed unread):
    # body-derived signals (markers, title, size, text, forms, widgets) then never match.
    # Not serialized (like body_window in dumps): fixtures may set it, goldens never show it.
    body_seen: bool = Field(default=True, exclude=True)
    # True when the body is longer than the window the guard read: the visible text counted
    # is then only part of the page, so "less text than N" signals never match (a page with
    # more than 64 KiB of inline script and style in <head> is not an interstitial).
    # Not serialized, like body_seen.
    window_truncated: bool = Field(default=False, exclude=True)
    # In-memory only; never written to history. Fixtures may hold at most
    # MARKER_SNIPPET_MAX hand-written characters here, for body_regex rules.
    body_window: str | None = None
    # In-memory only: the markers searched for in the window (found ones are in ``markers``),
    # so the classifier never scans the window again for them. None for fixtures.
    scanned_markers: frozenset[str] | None = Field(default=None, exclude=True)


def _content_type(headers: Mapping[str, str]) -> str | None:
    for k, v in headers.items():
        if k.lower() == "content-type":
            return str(v).split(";", 1)[0].strip().lower() or None
    return None


def _charset(headers: Mapping[str, str]) -> str | None:
    for k, v in headers.items():
        if k.lower() == "content-type":
            m = _CHARSET_RE.search(str(v))
            return m.group(1).lower() if m else None
    return None


def decode_window(raw: bytes, charset: str | None, *, truncated: bool = False) -> str | None:
    """Decode the first bytes of a body; None when no candidate encoding fits.

    Tries the charset of the Content-Type header, then one a ``<meta>`` tag declares in the
    first 4 KiB (each only when it is a page encoding, ``PAGE_ENCODINGS``), then UTF-8, then
    cp1252, each strictly; any decoder error moves on to the next. When the window was cut
    from a longer body (``truncated``), an incomplete multi-byte sequence at its end is not
    an error. Bytes with NUL characters are treated as binary.
    """
    if b"\x00" in raw:
        return None
    m = _META_CHARSET_RE.search(raw[:META_CHARSET_BYTES])
    meta = m.group(1).decode("ascii", "replace").lower() if m else None
    candidates = [c for c in (page_encoding(charset), page_encoding(meta)) if c]
    for enc in dict.fromkeys([*candidates, "utf-8", "cp1252"]):
        try:
            decoder = codecs.getincrementaldecoder(enc)(errors="strict")
            return decoder.decode(raw, final=not truncated)
        except Exception:  # noqa: S112 - any decoder failure means "not this encoding"
            continue
    return None


def page_encoding(label: str | None) -> str | None:
    """The Python codec for a declared charset, or None when it is not a page encoding."""
    if not label:
        return None
    name = label.strip().lower()
    name = _ENCODING_ALIASES.get(name, name)
    try:
        codec = codecs.lookup(name).name
    except LookupError:
        return None
    return codec if codec in PAGE_ENCODINGS else None


def _title(window: str, lower: str) -> str | None:
    """Text between the first ``<title ...>`` and the next ``</title``, or None.

    Linear in the window: one search for the opening tag, one ``find`` for the closing one.
    """
    m = _TITLE_OPEN_RE.search(window)
    if m is None:
        return None
    end = lower.find("</title", m.end())
    while end >= 0:
        rest = lower[end + 7 : end + 8]
        if rest == "" or rest == ">" or rest.isspace():
            return window[m.end() : end]
        end = lower.find("</title", end + 7)
    return None


def visible_text(window: str) -> str:
    """Text a reader would see: comments, scripts, styles and tags removed, spaces collapsed."""
    text = _INVISIBLE_RE.sub(" ", window)
    text = _TAG_RE.sub(" ", text)
    # str.split() splits on the same Unicode whitespace as \s+ and is far faster than a
    # regex substitution on a 64 KiB body (thousands of matches).
    return " ".join(html.unescape(text).split())


def extract_features(
    *,
    status: int | None,
    headers: Mapping[str, str],
    body: bytes | str | None,
    request_url: str | None,
    final_url: str | None,
    window_bytes: int = 65536,
    baseline_p50_bytes: int | None = None,
    markers: Iterable[str] | None = None,
    transport_error: bool = False,
    body_seen: bool = True,
    total_bytes: int | None = None,
) -> Features:
    """Compute features from a raw response. Only the first ``window_bytes`` of body are read.

    ``markers`` are the lower-case ``body_marker`` strings of the rule set (default: the
    bundled rules); only those found in the window are listed. ``body_seen=False`` means the
    body was never read (``body`` is ignored), so only status, header, cookie, URL and
    content-type signals can match. ``total_bytes`` is the full decoded length when ``body``
    is only its first part (an integration that decoded a window): size signals use it.
    Non-text content types (JSON, images) skip text analysis, so only status and header rules
    apply to them.
    """
    headers = headers or {}
    content_type = _content_type(headers)
    feats = Features(
        status=status,
        headers=redact_headers(headers),
        cookie_names=cookie_names(headers),
        request_url=request_url,
        final_url=final_url,
        content_type=content_type,
        baseline_p50_bytes=baseline_p50_bytes,
        transport_error=transport_error,
        body_seen=body_seen,
    )
    if body is None or not body_seen:
        return feats
    if isinstance(body, str):
        window = body[:window_bytes]
        feats.body_bytes = len(body.encode("utf-8", errors="replace"))
        raw_len = min(feats.body_bytes, window_bytes)
        feats.window_truncated = len(body) > window_bytes
    else:
        feats.body_bytes = max(len(body), total_bytes or 0)
        raw = bytes(body[:window_bytes])
        raw_len = len(raw)
        feats.window_truncated = feats.body_bytes > raw_len
        decoded = decode_window(raw, _charset(headers), truncated=feats.body_bytes > raw_len)
        if decoded is None:
            feats.decode_error = True
            return feats
        window = decoded
    if content_type is not None and content_type not in TEXT_TYPES:
        return feats
    feats.body_window = window
    lower = window.lower()
    raw_title = _title(window, lower)
    if raw_title is not None:
        title = _SPACE_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", raw_title))).strip()
        feats.title = title[:TITLE_MAX]
    feats.text_length = len(visible_text(window))
    feats.text_density = min(1.0, feats.text_length / raw_len) if raw_len else 0.0
    scanned = frozenset(bundled_markers() if markers is None else markers)
    feats.scanned_markers = scanned
    feats.markers = sorted({mk for mk in scanned if mk and mk in lower})
    feats.has_form_password = bool(_PASSWORD_RE.search(window))
    found = set(feats.markers)
    feats.has_captcha_widget = any(
        w in found if w in scanned else w in lower for w in CAPTCHA_WIDGET_MARKERS
    )
    return feats


def markers_for_fixture(features: Features, *, max_len: int = MARKER_SNIPPET_MAX) -> Features:
    """Drop ``body_window`` and clip markers so a Features object is safe to commit as a fixture.

    URLs are redacted and the text density is rounded to 4 places.
    """
    return features.model_copy(
        update={
            "body_window": None,
            "markers": [m[:max_len] for m in features.markers],
            "title": features.title[:max_len] if features.title else features.title,
            "request_url": redact_url(features.request_url) if features.request_url else None,
            "final_url": redact_url(features.final_url) if features.final_url else None,
            "text_density": round(features.text_density, 4),
        }
    )
