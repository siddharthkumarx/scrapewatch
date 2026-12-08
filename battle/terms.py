"""Terms of Service screen for the site list (fail closed).

A site is skipped when its Terms page names automated access at all (robots, spiders,
scrapers, crawlers, bots, data mining, automated means and the like), unless that sentence
only permits it. A site whose Terms cannot be found is recorded as ``none_found`` and kept,
as the price monitor this list starts from does. The screen records the result, the page it
read and the word it found; no sentence of the page is stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from battle.text import visible_text

_AUTOMATION = re.compile(
    r"\b(?:robots?|spiders?|spidering|scrap(?:e|es|ed|er|ers|ing)|screen[- ]?scrap\w*"
    r"|crawl(?:s|ed|er|ers|ing)?|data[- ]?(?:min(?:e|es|ing)|harvest\w*|extraction)"
    r"|harvest(?:s|ing)?\s+(?:data|information|content)|bots?|automat(?:ed|ic)\s+"
    r"(?:means|access|systems?|tools?|programs?|scripts?|software|devices?|process(?:es)?"
    r"|queries|data\s+collection|mechanisms?|methods?|technology|use|collection|retrieval))\b",
    re.I,
)
_PERMIT = re.compile(
    r"\b(?:you\s+may|(?:is|are)\s+(?:expressly\s+)?(?:permitted|allowed|welcome)"
    r"|we\s+(?:permit|allow|welcome)|free\s+to)\b",
    re.I,
)
_PROHIBIT = re.compile(
    r"\b(?:not|no|never|prohibit\w*|forbid\w*|restrict\w*|refrain|unauthori[sz]ed|without)\b",
    re.I,
)
_SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+|\n")
MIN_POLICY_CHARS = 400

TERMS_LINK_TEXT = re.compile(
    r"\b(?:terms\s+(?:of\s+(?:use|service|sale)|and\s+conditions|&\s+conditions)|terms"
    r"|conditions\s+of\s+use|legal(?:\s+notice)?|website\s+terms|site\s+terms)\b",
    re.I,
)
TERMS_HREF = re.compile(r"(?:terms|conditions|/legal\b|/tos\b|policies/terms)", re.I)
COMMON_TERMS_PATHS = (
    "/policies/terms-of-service",
    "/terms",
    "/terms-of-use",
    "/terms-of-service",
    "/terms-and-conditions",
    "/legal",
)


@dataclass(frozen=True)
class TermsResult:
    result: str  # ban | no_ban | none_found
    page: str | None  # path read
    word: str | None  # the automation word found (ban), else None
    note: str  # how it was decided


def screen(body: str) -> tuple[str, str | None]:
    """``(result, word)`` for one Terms page body: ban, no_ban, or none_found (no policy text)."""
    text = visible_text(body)
    if len(text) < MIN_POLICY_CHARS:
        return "none_found", None
    for sentence in _SENTENCE_END.split(text):
        m = _AUTOMATION.search(sentence)
        if m is None:
            continue
        permits = _PERMIT.search(sentence) and not _PROHIBIT.search(sentence)
        if not permits:
            return "ban", m.group(0).lower()
    return "no_ban", None
