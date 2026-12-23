"""Feature extraction: the only thing the guard (and fixtures) ever see of a response."""

from __future__ import annotations

import codecs
import contextlib
import html
import json
import re
from collections.abc import Callable, Iterable, Mapping
from urllib.parse import urljoin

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
# Site furniture: links, menus, the page header and footer, side notes, drop-downs and
# buttons. What is left is the text the page is about (``main_text_length``). An element the
# page never closes hides the rest of the window, as for scripts above.
_FURNITURE_RE = re.compile(
    r"<(a|nav|header|footer|aside|select|button)\b[^<>]*>.*?(?:</\1\s*>|\Z)",
    re.IGNORECASE | re.DOTALL,
)
_H1_OPEN_RE = re.compile(r"<h1\b[^<>]*>", re.IGNORECASE)
# Elements that are not the page's own text though no tag says so: the box of a cookie
# banner or consent prompt, and a site frame built from plain <div>s. Found by the name in
# their id or class (``own_markup``).
_BOX_OPEN_RE = re.compile(r"<(div|section|aside|dialog|form)\b([^<>]{1,600})>", re.IGNORECASE)
_BOX_NAME_RE = re.compile(
    r"\b(?:id|class)\s*=\s*[\"']?[^\"'<>]{0,200}?(?:cookie|consent|gdpr|onetrust|didomi|"
    r"usercentrics|truste|cmp[-_]|cmpbox|privacy[-_ ]?(?:banner|notice|modal|prompt|wall)|"
    r"(?<![\w-])(?:(?:site|page|main|global|top|bottom)[-_]?)?"
    r"(?:header|footer|navbar|navigation|nav|menu|sidebar)(?![a-z])|"
    # The cart badge of a shop, wherever it stands ("0 items" there is no empty listing).
    r"mini[-_]?(?:cart|basket)|(?:cart|basket)[-_]?(?:count|badge|icon|summary|link|toggle))",
    re.IGNORECASE,
)
NAMED_BOXES = 12  # boxes taken out of a page at most
_CONSENT_NAME_RE = re.compile(
    r"\b(?:id|class)\s*=\s*[\"']?[^\"'<>]{0,200}?(?:cookie|consent|gdpr|onetrust|didomi|"
    r"usercentrics|truste|cmp[-_]|cmpbox|privacy[-_ ]?(?:banner|notice|modal|prompt|wall))",
    re.IGNORECASE,
)
_FRAME_RE = re.compile(
    r"<(nav|header|footer|aside|select|button)\b[^<>]*>.*?(?:</\1\s*>|\Z)",
    re.IGNORECASE | re.DOTALL,
)
CONSENT_BOX_MIN = 40  # characters of text a consent box holds at least
CONSENT_REST_MAX = 20  # characters the rest of a page holds at most when it is a consent wall
HEADING_SCAN = 2000  # characters of an <h1> read at most
READ_ON_BELOW = 200  # visible characters in a cut window below which the guard reads on
READ_ON_FACTOR = 4  # how many windows it then reads (256 KiB with the default window)
# A page that is read on has up to four windows of markup and next to no text. A dozen notice
# patterns that each try every tag end of it cost a crafted page 0.29 s. Above this many
# characters of own markup a pattern of the shape ``>\s*words`` is tried only where text
# follows a tag end (``text_starts``), which finds the same matches.
OWN_SEARCH_CHARS = 65536
TEXT_STARTS_MAX = 2000  # more places than this: the page is full of text, search as usual
_TEXT_START_RE = re.compile(r">\s*+(?=[^<\s])")
_FORM_RE = re.compile(r"<form\b[^<>]*>.*?(?:</form\s*>|\Z)", re.IGNORECASE | re.DOTALL)
# A field a visitor fills in: a form with one is a form the captcha guards, not a gate.
_FIELD_RE = re.compile(
    r"<textarea\b|<select\b|<input\b(?![^<>]*(?:\btype\s*=\s*[\"']?"
    r"(?:hidden|submit|button|image|reset|checkbox|radio)\b"
    # A field the visitor never sees (a trap for robots) is no field to fill in either.
    r"|display\s*:\s*none|visibility\s*:\s*hidden|\shidden(?=[\s/>=])))",
    re.IGNORECASE,
)
# Text a browser with scripts never shows: it does not count as text the page holds.
_NOSCRIPT_RE = re.compile(r"<noscript\b[^<>]*>.*?(?:</noscript\s*>|\Z)", re.IGNORECASE | re.DOTALL)
# The start of a JSON error report whose end the window does not hold.
_JSON_ERROR_START_RE = re.compile(
    r"\s*\{\s*\"(?:error|errors|error_message|errormessage|fault|exception)\"\s*:\s*"
    r"(?:\"([^\"\\]{1,200})\"|[{\[]|true\b)",
    re.IGNORECASE,
)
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
    # The first <h1> of the page, whitespace collapsed, at most TITLE_MAX characters.
    heading: str | None = None
    # Visible text outside links, menus, header, footer, side notes, drop-downs and buttons.
    # None when it was not measured (a fixture without it): rules then use text_length.
    main_text_length: int | None = None
    # True when every captcha widget of the page sits in a form with a field to fill in
    # (a contact or newsletter form): the captcha guards the form, the page is no gate.
    captcha_guards_form: bool = False
    # A box named for cookies or consent holds text and the rest of the page (outside its
    # header, menus and footer, links counted) holds next to none: a consent wall.
    consent_only: bool = False
    # A JSON document that reports an error: its code and message, lower case, at most
    # MARKER_SNIPPET_MAX characters. None for any other body.
    json_error: str | None = None
    # A JSON document whose list of rows is empty and whose count says zero.
    json_empty: bool = False
    # The body stops before its end: shorter than Content-Length says, HTML that ends inside
    # a tag, a script or an open list, or JSON without its closing bracket.
    cut_off: bool = False
    baseline_p50_bytes: int | None = None  # from history, for empty-shell detection
    # In-memory only: what the title and the first heading read in other encodings, when
    # they look mis-decoded (a page in an encoding nobody declared). For ``headline`` rules.
    headline_alt: list[str] = Field(default_factory=list, exclude=True)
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
    # In-memory only, like body_window: the window without scripts, links, menus, header,
    # footer, side notes, drop-downs and buttons, for main_regex rules. None for fixtures
    # (those rules then read body_window).
    main_window: str | None = Field(default=None, exclude=True)
    # In-memory only: the window without scripts and styles, kept until the page's own text
    # has been measured from it (``measure_own_text``).
    shown_window: str | None = Field(default=None, exclude=True)
    # In-memory only. ``sniffed_html``: the body opens like an HTML document though its
    # content type says otherwise or nothing (a refusal page sent as octet-stream is still a
    # refusal page). ``empty_body``: a body was handed over and holds no byte.
    # ``redirect_target``: where the Location header of a 3xx that nobody followed points.
    # ``read_on``: these features come from the longer look (``READ_ON_FACTOR`` windows).
    sniffed_html: bool = Field(default=False, exclude=True)
    empty_body: bool = Field(default=False, exclude=True)
    redirect_target: str | None = Field(default=None, exclude=True)
    read_on: bool = Field(default=False, exclude=True)
    has_noscript: bool = Field(default=False, exclude=True)
    # In-memory only: bytes that are no text, under a content type that says so (an image,
    # a PDF, an archive). There is nothing for the guard to read, and nothing against it.
    binary_body: bool = Field(default=False, exclude=True)
    text_starts: list[int] | None = Field(default=None, exclude=True)  # of a long main_window
    text_starts_many: bool = Field(default=False, exclude=True)
    # In-memory only: the markers searched for in the window (found ones are in ``markers``),
    # so the classifier never scans the window again for them. None for fixtures.
    scanned_markers: frozenset[str] | None = Field(default=None, exclude=True)


def _content_type(headers: Mapping[str, str]) -> str | None:
    for k, v in headers.items():
        if k.lower() == "content-type" and v is not None:  # a header without a value is none
            return str(v).split(";", 1)[0].strip().lower() or None
    return None


def _charset(headers: Mapping[str, str]) -> str | None:
    for k, v in headers.items():
        if k.lower() == "content-type" and v is not None:
            m = _CHARSET_RE.search(str(v))
            return m.group(1).lower() if m else None
    return None


_TEXT_WORDS = ("json", "xml", "html", "javascript", "ecmascript", "yaml", "csv", "urlencoded")


def _says_text(content_type: str) -> bool:
    """True for a content type whose body is text (text/*, JSON, XML, a script, a form)."""
    return content_type.startswith("text/") or any(w in content_type for w in _TEXT_WORDS)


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
    if not raw.isascii():
        # Bytes that are valid UTF-8 with characters beyond ASCII are UTF-8, whatever the
        # header says: text in another encoding does not come out that way by chance, and a
        # notice in Cyrillic read under a wrong ISO-8859-1 label matched no rule.
        try:
            return codecs.getincrementaldecoder("utf-8")(errors="strict").decode(
                raw, final=not truncated
            )
        except UnicodeDecodeError:
            pass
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


def _plain(markup: str) -> str:
    """Markup without its tags, character references resolved, spaces collapsed."""
    # str.split() splits on the same Unicode whitespace as \s+ and is far faster than a
    # regex substitution on a 64 KiB body (thousands of matches).
    return " ".join(html.unescape(_TAG_RE.sub(" ", markup)).split())


def visible_text(window: str) -> str:
    """Text a reader would see: comments, scripts, styles and tags removed, spaces collapsed."""
    return _plain(_INVISIBLE_RE.sub(" ", window))


def _without_named_boxes(shown: str, taken: list[str] | None = None) -> str:
    """``shown`` without the elements named for cookies, consent or the site's frame.

    ``taken`` collects the markup of the cookie and consent boxes that were taken out.
    """
    out: list[str] = []
    pos = boxes = 0
    for m in _BOX_OPEN_RE.finditer(shown):
        if m.start() < pos or not _BOX_NAME_RE.search(m.group(2)):
            continue
        tag = m.group(1).lower()
        depth, end = 1, len(shown)
        for t in re.finditer(rf"<(/?){tag}\b", shown[m.end() :], re.IGNORECASE):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                close = shown.find(">", m.end() + t.end())
                end = len(shown) if close < 0 else close + 1
                break
        out.append(shown[pos : m.start()])
        if taken is not None and _CONSENT_NAME_RE.search(m.group(2)):
            taken.append(shown[m.end() : end])
        pos = end
        boxes += 1
        if boxes >= NAMED_BOXES:
            break
    out.append(shown[pos:])
    return " ".join(out)


def own_markup(shown: str) -> str:
    """The page's own markup, from markup that has its scripts and styles removed.

    Links, menus, header, footer, side notes, drop-downs and buttons are taken out, and so
    are the elements whose id or class names them: the box of a cookie banner or consent
    prompt, and a header, footer, menu or sidebar built from plain ``<div>``s.
    """
    return _FURNITURE_RE.sub(" ", _without_named_boxes(shown))


def measure_own_text(feats: Features) -> Features:
    """Fill in ``main_text_length`` and ``consent_only`` of extracted features, once.

    A second call, and a call on features that were loaded from a fixture, changes nothing.
    """
    shown = feats.shown_window
    if shown is None:
        return feats
    feats.shown_window = None
    consent_boxes: list[str] = []
    unboxed = _without_named_boxes(shown, consent_boxes)
    feats.main_window = _FURNITURE_RE.sub(" ", unboxed)
    feats.main_text_length = len(_plain(_scripted(feats.main_window, feats.has_noscript)))
    if consent_boxes and len(_plain(" ".join(consent_boxes))) >= CONSENT_BOX_MIN:
        rest = len(_plain(_FRAME_RE.sub(" ", unboxed)))
        feats.consent_only = rest < CONSENT_REST_MAX and not feats.window_truncated
    return feats


def _scripted(markup: str, has_noscript: bool) -> str:
    """``markup`` as a browser with scripts shows it: without what ``<noscript>`` holds."""
    return _NOSCRIPT_RE.sub(" ", markup) if has_noscript else markup


def looks_like_html(window: str) -> bool:
    """True when a body opens the way an HTML document does."""
    start = window[:512].lstrip("\ufeff \t\r\n").lower()
    return start.startswith(("<!doctype html", "<html", "<head>", "<body"))


def text_starts(own: str) -> list[int] | None:
    """Where text begins right after a tag end in ``own``, or None when in too many places.

    Each place is the index of the first character of the text. A long run of tags with
    nothing between them has none, however long it is.
    """
    out: list[int] = []
    for m in _TEXT_START_RE.finditer(own):
        if len(out) >= TEXT_STARTS_MAX:
            return None
        out.append(m.end())
    return out


def main_text(window: str) -> str:
    """Visible text of the page's own (see ``own_markup``)."""
    return _plain(own_markup(_INVISIBLE_RE.sub(" ", window)))


# Encodings a page may be in when nothing declares one and its bytes are not UTF-8.
LEGACY_ENCODINGS = (
    "cp1251", "koi8_r", "cp1256", "shift_jis", "euc_jp", "gb18030", "big5", "euc_kr",
    "cp1250", "iso8859_7", "cp1255", "cp874", "cp1254",
)  # fmt: skip


def other_readings(text: str | None) -> list[str]:
    """What a title reads in other encodings, when it looks mis-decoded; else nothing.

    A page in an encoding nobody declared is decoded as cp1252 (or read as Latin-1), and its
    title is then a row of accented Latin letters. When over a third of a title's characters
    are outside ASCII and all of them fit one byte, its bytes are read again in each legacy
    encoding. Only a ``headline`` rule uses the readings, and it wants a whole phrase: a
    title that was decoded right reads as nothing in the other encodings.
    """
    if not text or text.isascii():
        return []
    letters = [c for c in text if not c.isspace()]
    if sum(ord(c) > 127 for c in letters) * 3 <= len(letters):
        return []
    raw = None
    for enc in ("latin-1", "cp1252"):
        try:
            raw = text.encode(enc)
            break
        except UnicodeEncodeError:
            continue
    if raw is None:
        return []
    out: list[str] = []
    for enc in LEGACY_ENCODINGS:
        try:
            out.append(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    return out


def _heading(shown: str) -> str | None:
    """Text of the first ``<h1>`` in markup that has its scripts removed, or None."""
    m = _H1_OPEN_RE.search(shown)
    if m is None:
        return None
    chunk = shown[m.end() : m.end() + HEADING_SCAN]
    end = chunk.lower().find("</h1")
    text = _plain(chunk if end < 0 else chunk[:end])
    return text[:TITLE_MAX] or None


def _guards_form(shown_lower: str) -> bool:
    """True when every captcha widget sits in a form that has a field to fill in."""
    total = sum(shown_lower.count(w) for w in CAPTCHA_WIDGET_MARKERS)
    if not total:
        return False
    guarded = 0
    for m in _FORM_RE.finditer(shown_lower):
        form = m.group(0)
        inside = sum(form.count(w) for w in CAPTCHA_WIDGET_MARKERS)
        if inside and _FIELD_RE.search(form):
            guarded += inside
    return guarded == total


# --- JSON answers ----------------------------------------------------------------------------

_NOT_AN_ERROR = frozenset({"", "0", "false", "none", "null", "no", "ok", "success"})
_ERROR_WORDS = frozenset(
    {"error", "fail", "failed", "failure", "denied", "forbidden", "unauthorized",
     "unauthorised", "blocked", "invalid", "ko", "nok"}
)  # fmt: skip
_ERROR_KEYS = (
    "error", "errors", "error_code", "errorcode", "error_message", "errormessage",
    "error_description", "errormsg", "errmsg", "fault", "exception",
)  # fmt: skip
_STATUS_KEYS = ("status", "statuscode", "status_code", "httpstatus", "http_status")
_SAID_KEYS = ("message", "msg", "detail", "title", "reason", "code", "status", "type")
# Keys under which an API keeps its rows, and keys that say how many there are.
_ROW_KEYS = frozenset(
    {"data", "items", "results", "result", "records", "rows", "hits", "entries", "edges",
     "nodes", "docs", "products", "list"}
)  # fmt: skip
_COUNT_KEYS = frozenset(
    {"total", "count", "total_count", "totalcount", "total_results", "totalresults",
     "totalitems", "total_items", "nbhits", "numfound", "found", "totalhits", "total_hits",
     "recordstotal", "totalelements"}
)  # fmt: skip
_ITEM_KEYS = ("id", "name", "title", "sku", "url", "slug", "price")
JSON_DEPTH = 4


def _says_error(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in _NOT_AN_ERROR
    if isinstance(value, float) and not value.is_integer():
        return False  # a measurement ("error": 0.2), not a report
    return bool(value)


# What a refusal says, in the few words an API spends on it.
_REFUSAL_RE = re.compile(
    r"forbidden|access denied|\bdenied\b|not allowed|\bblocked\b|\bbanned\b|captcha|throttl|"
    r"rate.?limit|too many requests|quota|unauthori[sz]ed|unauthenticated|not authenticated|"
    r"authenti[cz]ation|\blog ?in\b|\bsign ?in\b|not found|permission|\bbot\b|automated|"
    r"unavailable|maintenance",
    re.IGNORECASE,
)
_MESSAGE_KEYS = ("message", "msg", "detail", "reason")
# What an answer that is only a report carries beside the report: where, when, which request.
_REPORT_KEYS = frozenset(
    {*_ERROR_KEYS, *_STATUS_KEYS, *_SAID_KEYS, "success", "ok", "description", "hint",
     "timestamp", "time", "date", "path", "url", "uri", "instance", "method", "request_id",
     "requestid", "req_id", "trace_id", "traceid", "trace", "correlation_id", "correlationid",
     "documentation_url", "docs", "doc_url", "help", "more_info", "moreinfo", "retry_after",
     "retryafter", "version", "api_version"}
)  # fmt: skip
# A key that asks for a captcha ("captcha", "captcha_url", "requires_captcha"), not one that
# describes a setting ("captcha_provider").
_CAPTCHA_KEY_RE = re.compile(
    r"^(?:(?:requires?|needs?|show|solve|is)[_-]?)?captcha"
    r"(?:[_-]?(?:required|needed|url|uri|challenge|image|img|id|sid))?$"
)


def _bare(low: dict[str, object], skip: str | None = None) -> bool:
    """True when the object holds nothing but a report.

    Every key is one a report carries (the message, a code, a request id), or holds nothing.
    ``{"sku": "A-1", "in_stock": false, "message": "Currently unavailable"}`` is an item
    that says something about itself: the ``sku`` makes it one.
    """
    return all(k in _REPORT_KEYS or k == skip or not v for k, v in low.items())


def _only_a_message(low: dict[str, object]) -> str | None:
    """The message of a small object that is nothing but a refusal, or None.

    ``{"message": "Forbidden"}`` and ``{"detail": "Request was throttled."}`` carry no
    ``error`` key. A message that says a refusal, in an object that holds nothing else
    (``_bare``): an item, a comment or a row list has more to it.
    """
    if not 1 <= len(low) <= 6 or any(isinstance(v, (dict, list)) and v for v in low.values()):
        return None
    if not _bare(low):
        return None
    for key in _MESSAGE_KEYS:
        value = low.get(key)
        if isinstance(value, str) and _REFUSAL_RE.search(value):
            return value
    return None


def _holds_something(data: object) -> bool:
    """True when the ``data`` of a GraphQL answer holds a value (not only nulls)."""
    if isinstance(data, dict):
        return any(v not in (None, [], {}, "") for v in data.values())
    return bool(data)


def _leaves(value: object, depth: int = 0) -> list[str]:
    """Short strings and numbers inside a JSON value, for the error text."""
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (str, int)):
        return [str(value)[:80]]
    if depth >= JSON_DEPTH:
        return []
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
    out: list[str] = []
    for item in list(items)[:8]:
        out.extend(_leaves(item, depth + 1))
    return out


def _http_error(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return isinstance(value, int) and 400 <= value <= 599


def json_error(doc: object) -> str | None:
    """What a JSON document says went wrong, or None when it reports no error.

    An error is a top-level ``error`` (or ``errors``, ``fault``, ``exception``, an error code
    or message) with a value, ``success`` or ``ok`` that is false (or 0 beside a message, in
    an object that holds nothing else), a ``status`` that is an HTTP error code or, in an
    object that says something or holds nothing else, an error word, a ``code`` from 400 to
    599 beside a message, a small object that is nothing but a message of refusal, or one
    that is nothing but a request for a captcha. "Holds nothing else" is ``_bare``: a record
    about a product, a comment or a job has keys of its own, and what it says is its data.
    ``errors`` beside ``data`` that holds something (a GraphQL answer with part of its data)
    is not judged. A number under ``error`` or ``errors`` in an object that says nothing
    else is a count or a measurement, not a report.
    """
    if not isinstance(doc, dict):
        return None
    low = {str(k).lower(): v for k, v in doc.items()}
    said = any(isinstance(low.get(k), str) and low[k] for k in ("message", "msg", "detail"))
    hit = False
    for key in _ERROR_KEYS:
        if key in low and _says_error(low[key]):
            if key == "errors" and _holds_something(low.get("data")):
                continue
            number = isinstance(low[key], (int, float)) and not isinstance(low[key], bool)
            if key in ("error", "errors") and number and not said and len(low) > 2:
                continue
            hit = True
    for key in ("success", "ok"):
        value = low.get(key)
        if value is False or (isinstance(value, str) and value.strip().lower() == "false"):
            hit = True
        if value == 0 and not isinstance(value, bool) and said and _bare(low):
            hit = True  # {"success": 0, "skipped": 12, "message": ...} counts imports
    for key in _STATUS_KEYS:
        value = low.get(key)
        word = isinstance(value, str) and value.strip().lower() in _ERROR_WORDS
        # "status": "failed" in a record about a job is the job's state, not this answer's.
        if _http_error(value) or (word and (said or _bare(low))):
            hit = True
    if _http_error(low.get("code")) and said and len(low) <= 6:
        hit = True
    extra: list[str] = []
    message = _only_a_message(low)
    if message is not None:
        hit = True
        extra.append(message[:80])
    if len(low) <= 4:
        for key, value in low.items():
            if _CAPTCHA_KEY_RE.match(key) and _says_error(value) and _bare(low, skip=key):
                hit = True
                extra.append("captcha")
    if not hit:
        return None
    words: list[str] = list(extra)
    for key in (*_ERROR_KEYS, *_STATUS_KEYS, *_SAID_KEYS):
        if key in low:
            words.extend(_leaves(low[key]))
    text = " ".join(dict.fromkeys(" ".join(words).lower().split()))
    return text[:MARKER_SNIPPET_MAX] or "error"


def _rows(doc: dict[str, object], depth: int = 0) -> int | None:
    """Rows under the row keys of a JSON object; None when it holds no row list."""
    rows: int | None = None
    for key, value in doc.items():
        if str(key).lower() in _ROW_KEYS and isinstance(value, list):
            rows = (rows or 0) + len(value)
        elif isinstance(value, dict) and depth < JSON_DEPTH:
            inner = _rows(value, depth + 1)
            if inner is not None:
                rows = (rows or 0) + inner
    return rows


def _counts(doc: dict[str, object], depth: int = 0) -> int | None:
    """The largest count a JSON object states anywhere (``total``, ``count`` and the like)."""
    best: int | None = None
    for key, value in doc.items():
        if isinstance(value, dict) and depth < JSON_DEPTH:
            inner = _counts(value, depth + 1)
            if inner is not None:
                best = inner if best is None else max(best, inner)
        elif (
            str(key).lower() in _COUNT_KEYS
            and isinstance(value, int)
            and not isinstance(value, bool)
        ):
            best = value if best is None else max(best, value)
    return best


def json_empty(doc: object) -> bool:
    """True for a JSON object whose row list is empty and whose count says zero.

    A bare ``[]`` or an empty list without a count is not judged: it can be the honest end of
    a paged list. An object with an id, a name or a price of its own is an item, not a list.
    """
    if not isinstance(doc, dict):
        return False
    low = {str(k).lower(): v for k, v in doc.items()}
    if any(low.get(k) for k in _ITEM_KEYS):
        return False
    return _rows(doc) == 0 and _counts(doc) == 0


def _parse_json(window: str) -> object:
    """The JSON document in ``window``; ``_NO_JSON`` when it is not one."""
    text = window.lstrip("\ufeff \t\r\n")
    if not text.startswith(("{", "[")):
        return _NO_JSON
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return _NO_JSON


_NO_JSON = object()

# --- bodies that stop before their end --------------------------------------------------------

TAIL_BYTES = 4096  # the end of a body, where a complete HTML document closes
SHORT_BY = 1024  # bytes a body must miss of its Content-Length before that counts
_CONTAINERS = ("div", "table", "ul", "ol", "main", "section", "article")
COUNT_MAX_BYTES = 4 * 1024 * 1024  # bodies above this are not searched for open elements


def _header(headers: Mapping[str, str], name: str) -> str | None:
    for k, v in headers.items():
        if k.lower() == name:
            return str(v)
    return None


def _shorter_than_declared(headers: Mapping[str, str], received: int) -> bool:
    """True when Content-Length promised over ``SHORT_BY`` bytes more than arrived.

    Only for a body sent as it is: with a Content-Encoding the length counts compressed
    bytes. The margin covers a client that took the encoding away and kept the old length (a
    compressed copy is never that much longer than its content).
    """
    declared = (_header(headers, "content-length") or "").strip()
    encoding = (_header(headers, "content-encoding") or "identity").strip().lower()
    if not declared.isdigit() or encoding not in ("", "identity"):
        return False
    return received > 0 and int(declared) - received > SHORT_BY


def _html_cut(tail: str, whole: Callable[[], str | None]) -> bool:
    """True when an HTML document stops before its end.

    ``tail`` is the lower-cased end of the body; ``whole`` gives all of it, lower-cased, or
    None when it is not at hand. A document that closes ``body`` or ``html`` near its end is
    complete. One that does not is cut when it ends inside a tag, inside a script or a style,
    or with a ``div``, a list, a table or a section still open: a page written without the
    optional closing tags leaves none of those open.
    """
    if "</html" in tail or "</body" in tail:
        return False
    last_open = tail.rfind("<")
    if last_open > tail.rfind(">") and tail[last_open + 1 : last_open + 2].isalpha():
        return True
    for name in ("script", "style"):
        if tail.rfind("<" + name) > tail.rfind("</" + name):
            return True
    lower = whole()
    if lower is None:
        return False
    if lower.rfind("<script") > lower.rfind("</script"):
        return True
    return any(lower.count("<" + name) > lower.count("</" + name) for name in _CONTAINERS)


def _json_cut(window: str) -> bool:
    """True when JSON text that ends with a bracket is still not a whole document.

    A list cut right after one of its objects ends with ``}`` like a whole one. Lines of
    JSON (one document a line) are whole when their last line is.
    """
    last = window.rstrip().rsplit("\n", 1)[-1].strip()
    return _parse_json(last) is _NO_JSON and not _json_stream(last)


def _json_stream(text: str) -> bool:
    """True when the text is whole JSON documents one after another (``{"a":1}{"a":2}``)."""
    decoder = json.JSONDecoder()
    pos, docs = 0, 0
    while pos < len(text):
        try:
            _, pos = decoder.raw_decode(text, pos)
        except (ValueError, RecursionError):
            return False
        docs += 1
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1
    return docs > 1


def _incomplete(
    headers: Mapping[str, str],
    status: int | None,
    content_type: str | None,
    body: bytes | str,
    window: str,
    truncated: bool,
    received: int,
    parsed: bool = False,
) -> bool:
    """True when the body stops before its end (see ``Features.cut_off``).

    ``parsed``: the window is the whole body and is one JSON document.
    """
    if status in (204, 304) or not body:
        return False
    if isinstance(body, bytes):
        if _shorter_than_declared(headers, received):
            return True
        if received > len(body):
            return False  # the integration handed over only the first part: no end to read
        tail = body[-TAIL_BYTES:].decode("utf-8", errors="replace").lower()
    else:
        # Text has at most as many bytes in the encoding it came in as it has in UTF-8
        # (UTF-16 apart), so a length that promises more than that was not kept.
        wide = (_charset(headers) or "").startswith(("utf-16", "utf-32", "ucs", "unicode"))
        if not truncated and not wide and _shorter_than_declared(headers, received):
            return True
        tail = body[-TAIL_BYTES:].lower()
    kind = content_type or ""
    start = window[:1024].lstrip("\ufeff \t\r\n").lower()
    if "json" in kind:
        if not start.startswith(("{", "[")):
            return False
        if not tail.rstrip().endswith(("}", "]")):
            return True
        return not truncated and not parsed and _json_cut(window)
    if kind not in ("text/html", "application/xhtml+xml", ""):
        return False
    if not (start.startswith("<!doctype html") or (kind and "<html" in start)):
        return False

    def whole() -> str | None:
        if not truncated:
            return window.lower()
        if len(body) > COUNT_MAX_BYTES:
            return None
        return body.lower() if isinstance(body, str) else body.lower().decode("latin-1")

    return _html_cut(tail, whole)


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
    read_on: bool = True,
    own_text: bool = True,
) -> Features:
    """Compute features from a raw response. Only the first ``window_bytes`` of body are read.

    ``markers`` are the lower-case ``body_marker`` strings of the rule set (default: the
    bundled rules); only those found in the window are listed. ``body_seen=False`` means the
    body was never read (``body`` is ignored), so only status, header, cookie, URL and
    content-type signals can match. ``total_bytes`` is the full decoded length when ``body``
    is only its first part (an integration that decoded a window): size signals use it.
    When the window holds under ``READ_ON_BELOW`` characters of visible text and the body goes
    on (a page that opens with more script and style than the window holds), the guard reads
    a window ``READ_ON_FACTOR`` times as long instead, once (``read_on=False`` turns that off).
    ``own_text=False`` leaves the page's own text (``main_text_length``, ``consent_only``)
    unmeasured until a rule asks for it (``measure_own_text``); the classifier does that.
    A body that is a JSON document (whatever its content type, read whole) is parsed for an
    error report and for an empty row list. Other non-text content types (images, XML) skip
    text analysis, so only status and header rules apply to them.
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
    if status is not None and 300 <= status <= 399 and (not final_url or final_url == request_url):
        # Nobody followed this redirect: where it points is all there is to judge it by.
        location = _header(headers, "location")
        if location and location != "None":
            with contextlib.suppress(ValueError):
                feats.redirect_target = urljoin(request_url or "", location.strip())
    if body is None or not body_seen:
        return feats
    given: object = body
    if isinstance(given, (bytearray, memoryview)):  # what a socket or a buffer hands over
        body = bytes(given)
    feats.empty_body = len(body) == 0 and not total_bytes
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
            feats.binary_body = content_type is not None and not _says_text(content_type)
            if b"\x00" in raw or (content_type is not None and content_type not in TEXT_TYPES):
                return feats
            # Neither the declared charset, UTF-8 nor cp1252 fits: an encoding nobody declared.
            # Read the bytes as Latin-1, so that the markup, the markers and the amount of
            # text can still be judged (the label is ``unknown`` when no rule matches).
            decoded = raw.decode("latin-1")
        window = decoded
    doc = _NO_JSON if feats.window_truncated else _parse_json(window)
    if doc is not _NO_JSON:
        feats.json_error = json_error(doc)
        feats.json_empty = json_empty(doc)
    elif feats.window_truncated and (content_type is None or "json" in content_type):
        m = _JSON_ERROR_START_RE.match(window, 1 if window.startswith("\ufeff") else 0)
        if m is not None:  # an error report longer than the window: its first key says so
            feats.json_error = (m.group(1) or "error").lower()
    feats.cut_off = _incomplete(
        headers,
        status,
        content_type,
        body,
        window,
        feats.window_truncated,
        feats.body_bytes,
        parsed=doc is not _NO_JSON,
    )
    if content_type not in TEXT_TYPES:
        feats.sniffed_html = looks_like_html(window)
        if content_type is not None and not feats.sniffed_html:
            return feats
    feats.body_window = window
    lower = window.lower()
    raw_title = _title(window, lower)
    if raw_title is not None:
        title = _SPACE_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", raw_title))).strip()
        feats.title = title[:TITLE_MAX]
    shown = _INVISIBLE_RE.sub(" ", window)  # the window without scripts, styles and comments
    feats.has_noscript = "<noscript" in lower
    feats.text_length = len(_plain(_scripted(shown, feats.has_noscript)))
    if feats.window_truncated and feats.text_length < READ_ON_BELOW and read_on:
        # The window holds scripts and styles and next to no text: nothing to judge the page
        # by. Read a longer window once (a refusal page can carry its script before its text).
        longer = extract_features(
            status=status, headers=headers, body=body, request_url=request_url,
            final_url=final_url, window_bytes=window_bytes * READ_ON_FACTOR,
            baseline_p50_bytes=baseline_p50_bytes, markers=markers,
            transport_error=transport_error, body_seen=body_seen, total_bytes=total_bytes,
            read_on=False, own_text=own_text,
        )  # fmt: skip
        longer.read_on = True
        return longer
    feats.shown_window = shown
    if own_text:
        measure_own_text(feats)
    feats.text_density = min(1.0, feats.text_length / raw_len) if raw_len else 0.0
    if "<h1" in lower:  # one substring scan, so a page without a heading costs no regex
        feats.heading = _heading(shown)
    if not (feats.title or "").isascii() or not (feats.heading or "").isascii():
        feats.headline_alt = [
            r for text in (feats.title, feats.heading) for r in other_readings(text)
        ]
    scanned = frozenset(bundled_markers() if markers is None else markers)
    feats.scanned_markers = scanned
    feats.markers = sorted({mk for mk in scanned if mk and mk in lower})
    feats.has_form_password = bool(_PASSWORD_RE.search(window))
    found = set(feats.markers)
    feats.has_captcha_widget = any(
        w in found if w in scanned else w in lower for w in CAPTCHA_WIDGET_MARKERS
    )
    if feats.has_captcha_widget:
        feats.captcha_guards_form = _guards_form(shown.lower())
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
            "heading": features.heading[:max_len] if features.heading else features.heading,
            "json_error": features.json_error[:max_len] if features.json_error else None,
            "request_url": redact_url(features.request_url) if features.request_url else None,
            "final_url": redact_url(features.final_url) if features.final_url else None,
            "text_density": round(features.text_density, 4),
        }
    )
