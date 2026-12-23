"""Redaction of secrets before anything is stored or reported.

Rules (docs/architecture.md "Privacy and security"):
- header names in ``SENSITIVE_HEADERS`` or matching ``SENSITIVE_HEADER_RE`` are dropped;
- cookies are reduced to their names;
- query parameters whose key matches ``SENSITIVE_QUERY_RE`` keep the key, value becomes
  ``[redacted]``;
- userinfo in URLs (``user:pass@host``) is removed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import SplitResult, unquote, urlsplit, urlunsplit

REDACTED = "[redacted]"

SENSITIVE_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "x-auth-token",
        "x-csrf-token",
        "x-xsrf-token",
    }
)
SENSITIVE_HEADER_RE = re.compile(r"(?i)(token|secret|key|auth|session|password|credential)")
# A query key is secret when it is one of the short names in full, or holds one of the words
# anywhere: ``session_id``, ``PHPSESSID``, ``jsessionid``, ``id_token``, ``refresh_token``,
# ``client_secret``, ``csrf_token``, ``X-Amz-Signature``, ``X-Amz-Security-Token`` and
# ``X-Amz-Credential`` of a signed download link (until 0.3.0 only the names in full counted).
SENSITIVE_QUERY_RE = re.compile(
    # ("token_type=bearer" and the like say what kind of secret it is, not the secret)
    r"(?i)^(?!.*[_-](?:type|kind|expires?|expires[_-]in|ttl|count)$)"
    # (a page token says where a list goes on, and max_tokens is a number: with these hidden,
    # every page of a list read the same in the history)
    r"(?!(?:next|prev|previous|page|paging|continuation|continue|sync|max|min|num|total)"
    r"[_-]?(?:page[_-]?)?tokens?$)"
    r"(?:key|auth|authorization|sid|sig|hash|code|otp|jwt|pwd|pass|passphrase|ticket|"
    r"auth[_-]?(?:code|key)|code[_-]verifier|"
    r".*(?:token|secret|passw(?:or)?d|signature|credential|session|sessid|csrf|xsrf|"
    r"(?:api|app|access|private|auth|secret|subscription|consumer|client|licen[sc]e)[_-]?key"
    r").*)$"
)
# A parameter in the path (";jsessionid=0A1B..." before the query), where a Java server puts
# the session of a client without cookies.
_PATH_PARAM_RE = re.compile(r";([^;=/?#]+)=([^;/?#]*)")

# Headers worth keeping for the guard and the cost meter (lower-case names).
KEPT_HEADERS: frozenset[str] = frozenset(
    {
        "content-type",
        "content-length",
        "content-encoding",
        "server",
        "via",
        "location",
        "retry-after",
        "cache-control",
        "etag",
        "last-modified",
        "vary",
        "cf-ray",
        "cf-mitigated",
        "cf-cache-status",
        "x-cache",
        "x-amz-cf-id",
        "x-amzn-waf-action",
        "x-datadome",
        "x-datadome-cid",
        "x-iinfo",
        "x-cdn",
        "x-akamai-transformed",
        "x-kasada-ac",
        "x-frame-options",
        "age",
        "warning",
        "x-cache-status",
    }
)


def is_sensitive_header(name: str) -> bool:
    """True for header names that may carry credentials; these are never stored."""
    lower = name.lower()
    return lower in SENSITIVE_HEADERS or bool(SENSITIVE_HEADER_RE.search(lower))


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return the allow-listed, redacted header subset safe to store.

    Names are lower-cased; only ``KEPT_HEADERS`` survive, and a sensitive name is dropped even
    when allow-listed. URL-valued headers (``location``) go through :func:`redact_url`.
    Repeated names are joined with ``", "``.
    """
    out: dict[str, str] = {}
    for name, value in _header_items(headers):
        lower = str(name).strip().lower()
        if lower not in KEPT_HEADERS or is_sensitive_header(lower):
            continue
        text = str(value)
        if lower == "location":
            text = redact_url(text)
        out[lower] = f"{out[lower]}, {text}" if lower in out else text
    return out


def cookie_names(headers: Mapping[str, str]) -> list[str]:
    """Extract cookie names from Set-Cookie / Cookie headers; values are never returned.

    Works with plain dicts and with multi-value header objects (``get_list`` in httpx,
    ``getlist`` in urllib3/requests); several Set-Cookie values merged into one string with
    commas are split on the comma that starts a new ``name=`` pair.
    """
    names: list[str] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        name = name.strip()
        if name and name not in seen and _COOKIE_NAME_RE.fullmatch(name):
            seen.add(name)
            names.append(name)

    for name, value in _header_items(headers, multi=("set-cookie", "cookie")):
        lower = str(name).lower()
        if lower == "set-cookie":
            for one in _SET_COOKIE_SPLIT_RE.split(str(value)):
                first = one.split(";", 1)[0]
                if "=" in first:
                    add(first.split("=", 1)[0])
        elif lower == "cookie":
            for pair in str(value).split(";"):
                if "=" in pair:
                    add(pair.split("=", 1)[0])
    return names


# An email address in a path, a query or a fragment, written with ``@`` or ``%40``. The name
# after the last dot must be letters only and no file ending, so ``logo@2x.png`` and
# ``lib@1.2.min.js`` stay as they are.
_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._+\-]{1,64}(?:@|%40)[A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){0,8}"
    r"\.([A-Za-z]{2,24})(?![A-Za-z0-9\-])",
    re.IGNORECASE,
)
_FILE_ENDINGS = frozenset(
    {
        *("png", "jpg", "jpeg", "gif", "webp", "avif", "svg", "ico", "bmp"),
        *("js", "mjs", "css", "map", "min", "json", "xml", "html", "htm", "php", "asp", "aspx"),
        *("jsp", "txt", "csv", "pdf", "zip", "gz", "woff", "woff2", "ttf", "otf", "eot"),
        *("mp3", "mp4", "webm", "mov"),
    }
)
EMAIL = "[email]"


def _redact_emails(text: str) -> str:
    if "@" not in text and "%40" not in text:
        return text
    return _EMAIL_RE.sub(
        lambda m: m.group(0) if m.group(1).lower() in _FILE_ENDINGS else EMAIL, text
    )


def redact_url(url: str, *, emails: bool = True) -> str:
    """Strip userinfo, replace secret-looking query values and email addresses.

    The query string is rewritten pair by pair without re-encoding, so a URL without secrets
    comes back byte for byte. Key=value pairs in the fragment are treated the same way. A URL
    that cannot be parsed loses its query and fragment rather than leaking them.

    An email address anywhere after the host becomes ``[email]`` (since 0.3.0): a URL is
    stored with every response, and a sign-up or unsubscribe link carries the address of a
    person. ``emails=False`` keeps them, for a key that must tell two URLs apart and is
    never shown. A phone number cannot be told from a product number and is kept.
    """
    cleaned = _redact_secrets(url)
    if not emails:
        return cleaned
    head, sep, rest = cleaned.partition("://")
    if not sep:
        return _redact_emails(cleaned)
    host, slash, after = rest.partition("/")
    for mark in "?#":  # a URL without a path: the query or the fragment follows the host
        if mark in host:
            host, _, tail = host.partition(mark)
            after, slash = mark + tail + slash + after, ""
            break
    return head + sep + host + slash + _redact_emails(after)


def _redact_path_param(m: re.Match[str]) -> str:
    key = m.group(1)
    if SENSITIVE_QUERY_RE.match(unquote(key).strip()):
        return f";{key}={REDACTED}"
    return m.group(0)


def _redact_secrets(url: str) -> str:
    try:
        parts = urlsplit(url)
        netloc = parts.netloc
        if "@" in netloc:
            netloc = netloc.rsplit("@", 1)[1]
        rebuilt = SplitResult(
            parts.scheme,
            netloc,
            _PATH_PARAM_RE.sub(_redact_path_param, parts.path) if ";" in parts.path else parts.path,
            _redact_pairs(parts.query),
            _redact_pairs(parts.fragment) if "=" in parts.fragment else parts.fragment,
        )
        return urlunsplit(rebuilt) if rebuilt != parts else url
    except ValueError:
        return url.split("?", 1)[0].split("#", 1)[0]


_COOKIE_NAME_RE = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_SET_COOKIE_SPLIT_RE = re.compile(r"[\r\n]+|,\s*(?=[!#$%&'*+\-.^_`|~0-9A-Za-z]+=)")


def _redact_pairs(query: str) -> str:
    if not query:
        return query
    out = []
    for pair in query.split("&"):
        key, sep, _value = pair.partition("=")
        if sep and SENSITIVE_QUERY_RE.match(unquote(key.replace("+", " ")).strip()):
            out.append(f"{key}={REDACTED}")
        else:
            out.append(pair)
    return "&".join(out)


def _header_items(headers: Any, multi: Iterable[str] = ()) -> list[tuple[str, str]]:
    """Header pairs, expanding multi-valued names when the object supports it."""
    if headers is None:
        return []
    wanted = {m.lower() for m in multi}
    getter = getattr(headers, "get_list", None) or getattr(headers, "getlist", None)
    items: list[tuple[str, str]] = []
    expanded: set[str] = set()
    if callable(getter) and wanted:
        for name in wanted:
            try:
                values = list(getter(name))
            except Exception:  # header objects vary; fall back to items()
                values = []
            if values:
                expanded.add(name)
                items.extend((name, str(v)) for v in values)
    raw = headers.items() if hasattr(headers, "items") else headers
    for name, value in raw:
        if str(name).lower() in expanded:
            continue
        items.append((str(name), str(value)))
    return items
