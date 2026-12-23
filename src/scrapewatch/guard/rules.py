"""Guard rules file loader. Format and versioning: docs/architecture.md "Guard rules YAML"."""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError

from scrapewatch import _yaml
from scrapewatch.errors import RulesError
from scrapewatch.models import GuardLabel

BUNDLED_RULES = Path(__file__).parent / "rules" / "guard-rules.yml"


class Signal(BaseModel):
    """One condition. Exactly one of the fields is set (validated by the loader)."""

    model_config = ConfigDict(extra="forbid")
    status: list[int] | None = None
    status_between: list[int] | None = None  # [low, high], both included
    status_not: list[int] | None = None  # any status but these (never a missing status)
    header: dict[str, str] | None = (
        None  # {"name": ..., "regex": ...} or {"name": ..., "exists": "true"}
    )
    cookie: str | None = None  # regex on cookie names
    body_marker: str | None = None  # case-insensitive substring in the body window
    body_regex: str | None = None
    # The same on the page's own markup: scripts, links, menus, header, footer, side notes,
    # drop-downs and buttons taken out.
    main_regex: str | None = None
    title_regex: str | None = None
    # Phrases the page calls itself by: the title or the first <h1>, whole or one of their
    # parts between separators ("Access Denied | Shop"). Case and closing punctuation are
    # ignored; a phrase that ends in * matches as a start.
    headline: list[str] | None = None
    final_url_regex: str | None = None
    content_type: str | None = None  # prefix match
    size_below: int | None = None  # body_bytes < n
    size_below_baseline_pct: int | None = None  # body_bytes < pct% of baseline p50
    text_density_below: float | None = None
    text_length_below: int | None = None
    main_text_below: int | None = None  # visible text outside links, menus, header and footer
    has_form_password: bool | None = None
    has_captcha_widget: bool | None = None
    captcha_guards_form: bool | None = None  # every widget sits in a form with a field
    consent_only: bool | None = None  # a cookie or consent box is nearly all the page holds
    json_error_regex: str | None = None  # regex on what a JSON answer says went wrong
    json_empty: bool | None = None  # a JSON answer with an empty row list and a count of zero
    cut_off: bool | None = None  # the body stops before its end
    empty_body: bool | None = None  # a body was handed over and holds no byte
    locale_changed: bool | None = None  # the final URL names another country than the request


class Group(BaseModel):
    """All signals in ``all`` must match."""

    model_config = ConfigDict(extra="forbid")
    all: list[Signal] = Field(min_length=1)


class GuardRule(BaseModel):
    """One rule; matches when any group matches."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")
    vendor: str | None = None
    label: GuardLabel
    confidence: float = Field(ge=0.0, le=1.0)
    any: list[Group] = Field(min_length=1)
    notes: str | None = None
    since: str | None = None  # rules_version that introduced the rule


_TAG_END = r">\s*"


def begins_with_text(regex: str) -> bool:
    """True when every match of ``regex`` begins with a character that is no ``<`` and no space.

    Read from the parsed pattern, and cautious: False whenever that cannot be told (a part
    that may be empty all the way through, a negated class, a back-reference, a parser this
    code does not know). False only costs time, never a match.
    """
    try:
        from re import _constants as c  # type: ignore[attr-defined]
        from re import _parser  # type: ignore[attr-defined]

        def klass(items: Any) -> bool:  # may this character class hold "<" or a space?
            for op, av in items:
                if op is c.LITERAL:
                    if av == 60 or chr(av).isspace():
                        return True
                elif op is c.RANGE:
                    low, high = av
                    if high - low > 0x3000 or any(
                        n == 60 or chr(n).isspace() for n in range(low, high + 1)
                    ):
                        return True
                elif op is c.CATEGORY and av in (c.CATEGORY_DIGIT, c.CATEGORY_WORD):
                    continue
                else:  # NEGATE, \s, \W, \D and anything unknown
                    return True
            return False

        def first(seq: Any) -> tuple[bool, bool]:  # (may begin badly, may be empty)
            for op, av in seq:
                bad, empty = item(op, av)
                if bad:
                    return True, True
                if not empty:
                    return False, False
            return False, True

        def item(op: Any, av: Any) -> tuple[bool, bool]:
            if op is c.LITERAL:
                return av == 60 or chr(av).isspace(), False
            if op is c.IN:
                return klass(av), False
            if op in (c.MAX_REPEAT, c.MIN_REPEAT, c.POSSESSIVE_REPEAT):
                bad, empty = first(av[2])
                return bad, empty or av[0] == 0
            if op is c.SUBPATTERN:
                return first(av[3])
            if op is c.ATOMIC_GROUP:
                return first(av)
            if op is c.BRANCH:
                found = [first(alt) for alt in av[1]]
                return any(b for b, _ in found), any(e for _, e in found)
            if op in (c.AT, c.ASSERT, c.ASSERT_NOT):
                return False, True  # no width: says nothing about the first character
            return True, True  # ANY, NOT_LITERAL, GROUPREF, ...: cannot tell

        bad, empty = first(_parser.parse(regex, re.IGNORECASE))
    except Exception:
        return False
    return not bad and not empty


class GuardRuleSet(BaseModel):
    """The whole file."""

    model_config = ConfigDict(extra="forbid")
    schema_version: int
    rules_version: str  # calendar version, e.g. "2026.11.0"
    rules: list[GuardRule]

    _patterns: dict[str, re.Pattern[str]] = PrivateAttr(default_factory=dict)
    _phrases: dict[tuple[str, ...], tuple[frozenset[str], tuple[str, ...]]] = PrivateAttr(
        default_factory=dict
    )
    _markers: list[str] | None = PrivateAttr(default=None)
    _after_tag: dict[str, re.Pattern[str] | None] = PrivateAttr(default_factory=dict)

    def after_tag(self, regex: str) -> re.Pattern[str] | None:
        """For a regex of the shape "tag end, spaces, words": the compiled words; else None.

        Such a pattern can only match where text follows a tag end, so on a long page its
        ``words`` are tried at those places alone. None for every other shape, and when the
        words could begin with ``<`` or a space or be empty: those are searched as usual.
        """
        if regex not in self._after_tag:
            words = regex[len(_TAG_END) :] if regex.startswith(_TAG_END) else ""
            usable = bool(words) and begins_with_text(words)
            self._after_tag[regex] = re.compile(words, re.IGNORECASE) if usable else None
        return self._after_tag[regex]

    def by_id(self) -> dict[str, GuardRule]:
        """Index rules by id."""
        return {r.id: r for r in self.rules}

    def pattern(self, regex: str) -> re.Pattern[str]:
        """The compiled (case-insensitive) form of a regex used by a signal."""
        compiled = self._patterns.get(regex)
        if compiled is None:
            compiled = re.compile(regex, re.IGNORECASE)
            self._patterns[regex] = compiled
        return compiled

    def phrases(self, headline: list[str]) -> tuple[frozenset[str], tuple[str, ...]]:
        """The phrases of a ``headline`` signal: those to equal and those to start with."""
        key = tuple(headline)
        split = self._phrases.get(key)
        if split is None:
            exact = frozenset(norm_phrase(p) for p in headline if not p.rstrip().endswith("*"))
            starts = tuple(
                norm_phrase(p.rstrip()[:-1]) for p in headline if p.rstrip().endswith("*")
            )
            split = (exact, starts)
            self._phrases[key] = split
        return split

    def markers(self) -> list[str]:
        """Every ``body_marker`` string, lower-cased and sorted (cached)."""
        if self._markers is not None:
            return self._markers
        found = {
            s.body_marker.lower() for r in self.rules for g in r.any for s in g.all if s.body_marker
        }
        self._markers = sorted(found)
        return self._markers


_PHRASE_EDGE = (
    " \t!.\u2026\u3002\uff01?\uff1f\u00bf\u00a1:\uff1a;,\u00b7|-\u2013\u2014\u00bb\u00ab"
    "\"'\u201c\u201d\u2018\u2019()[]*"
)


def norm_phrase(text: str) -> str:
    """A title, a heading or a rule phrase as it is compared.

    Case folded, spaces collapsed, punctuation at both ends dropped.
    """
    return " ".join(text.casefold().split()).strip(_PHRASE_EDGE)


# A group that contains a quantifier and is itself quantified, e.g. (.*)+ or (a+)*: the
# classic catastrophic-backtracking shape. Rules must not use it.
_NESTED_QUANTIFIER_RE = re.compile(r"\((?:[^()\\]|\\.)*[*+}](?:[^()\\]|\\.)*\)[*+{]")
_ADJACENT_WILDCARDS_RE = re.compile(r"\.[*+]\??\.[*+]")
MAX_REGEX_LENGTH = 300
REGEX_FIELDS = (
    "cookie",
    "body_regex",
    "main_regex",
    "title_regex",
    "final_url_regex",
    "json_error_regex",
)
PHRASE_MAX = 80


def check_regex(regex: str) -> str | None:
    """Return a problem description when a rule regex is invalid or unbounded, else None."""
    if len(regex) > MAX_REGEX_LENGTH:
        return f"regex longer than {MAX_REGEX_LENGTH} characters: {regex[:40]!r}..."
    try:
        re.compile(regex)
    except re.error as exc:
        return f"regex {regex!r} does not compile: {exc}"
    if _NESTED_QUANTIFIER_RE.search(regex) or _ADJACENT_WILDCARDS_RE.search(regex):
        return f"regex {regex!r} has nested or adjacent unbounded quantifiers"
    return None


def _signal_problems(rule_id: str, signal: Signal) -> list[str]:
    set_fields = [k for k, v in signal.model_dump().items() if v is not None]
    if len(set_fields) != 1:
        return [f"{rule_id}: a signal must have exactly one key, got {set_fields or 'none'}"]
    problems: list[str] = []
    if signal.header is not None:
        keys = set(signal.header)
        if "name" not in keys or len(keys - {"name"}) != 1 or not keys & {"regex", "exists"}:
            problems.append(f"{rule_id}: header signal needs name and one of regex/exists")
        elif "exists" in keys and str(signal.header["exists"]).lower() != "true":
            problems.append(f'{rule_id}: header exists must be "true"')
        elif "regex" in keys and (msg := check_regex(signal.header["regex"])):
            problems.append(f"{rule_id}: {msg}")
    for field in REGEX_FIELDS:
        value = getattr(signal, field)
        if value is not None and (msg := check_regex(value)):
            problems.append(f"{rule_id}: {msg}")
    marker = signal.body_marker
    if marker is not None and (not marker.strip() or len(marker) > 200):
        problems.append(f"{rule_id}: body_marker must be 1 to 200 characters")
    between = signal.status_between
    if between is not None and (len(between) != 2 or between[0] > between[1]):
        problems.append(f"{rule_id}: status_between needs [low, high] with low <= high")
    if signal.headline is not None and (
        not signal.headline
        or any(not norm_phrase(p) or len(p) > PHRASE_MAX for p in signal.headline)
    ):
        problems.append(
            f"{rule_id}: headline needs phrases of 1 to {PHRASE_MAX} characters, none empty"
        )
    return problems


def _parse_file(path: Path) -> tuple[GuardRuleSet | None, list[str]]:
    try:
        raw = _yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, [f"cannot read {path}: {exc}"]
    except UnicodeDecodeError:
        return None, [f"{path} is not UTF-8 text (save it as UTF-8)"]
    except yaml.YAMLError as exc:
        return None, [f"{path} is not valid YAML: {exc}"]
    if not isinstance(raw, dict):
        return None, [f"{path} must contain a mapping"]
    try:
        ruleset = GuardRuleSet.model_validate(raw)
    except ValidationError as exc:
        errs = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:10]]
        return None, [f"{path}: {e}" for e in errs]
    problems: list[str] = []
    if ruleset.schema_version != 1:
        problems.append(f"{path}: unsupported schema_version {ruleset.schema_version}")
    seen: set[str] = set()
    for rule in ruleset.rules:
        if rule.id in seen:
            problems.append(f"{path}: duplicate rule id {rule.id}")
        seen.add(rule.id)
        for group in rule.any:
            for signal in group.all:
                problems.extend(_signal_problems(rule.id, signal))
    return ruleset, problems


def validate_rules_file(path: Path) -> list[str]:
    """Return a list of problems (empty when valid): schema, duplicate ids, bad regexes."""
    _, problems = _parse_file(Path(path))
    return problems


def load_rules(path: Path | None = None, *, extra: list[Path] | None = None) -> GuardRuleSet:
    """Load the bundled file (or ``path``) and merge ``extra`` files; later ids override earlier.

    Raises:
        RulesError: when a file is unreadable or invalid (the problems are listed).
    """
    base, problems = _parse_file(Path(path) if path else BUNDLED_RULES)
    if base is None or problems:
        raise RulesError("; ".join(problems))
    merged = {r.id: r for r in base.rules}
    for extra_path in extra or []:
        more, problems = _parse_file(Path(extra_path))
        if more is None or problems:
            raise RulesError("; ".join(problems))
        for rule in more.rules:
            merged[rule.id] = rule
    return GuardRuleSet(
        schema_version=base.schema_version,
        rules_version=base.rules_version,
        rules=list(merged.values()),
    )


@functools.lru_cache(maxsize=1)
def bundled_rules() -> GuardRuleSet:
    """The bundled rule set, loaded once per process."""
    return load_rules()


def bundled_markers() -> list[str]:
    """Markers of the bundled rule set (what ``extract_features`` looks for by default)."""
    return bundled_rules().markers()


def rule_fixture_paths(rules: GuardRuleSet, fixtures_dir: Path) -> dict[str, list[Path]]:
    """Map rule id -> fixture files; used by the test that fails when a rule has no fixture.

    A fixture belongs to the rule named in its ``rule:`` key; files without one are matched
    by name (``<rule id>.yml`` or ``<rule id>.<variant>.yml``).
    """
    out: dict[str, list[Path]] = {r.id: [] for r in rules.rules}
    for path in sorted(Path(fixtures_dir).glob("*.yml")):
        try:
            data = _yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        rule_id = data.get("rule") if isinstance(data, dict) else None
        if rule_id is None:
            stem = path.name[: -len(".yml")]
            rule_id = next((rid for rid in out if stem == rid or stem.startswith(rid + ".")), None)
        if rule_id in out:
            out[rule_id].append(path)
    return out
