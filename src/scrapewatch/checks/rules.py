"""Data rules file (rules.yml). Format: docs/architecture.md "Data rules YAML"."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from scrapewatch import _yaml
from scrapewatch.checks.expr import compile_expr
from scrapewatch.errors import RulesError
from scrapewatch.models import Severity

# Normalizer names a rules file may use (docs/architecture.md section 10).
KNOWN_NORMALIZERS: frozenset[str] = frozenset(
    {
        "passthrough",
        "price",
        "number",
        "date",
        "whitespace",
        "html_entities",
        "strip_tags",
        "mojibake",
        "url",
    }
)

FieldType = Literal[
    "string", "number", "integer", "boolean", "date", "datetime", "url", "object", "array"
]


class FieldRule(BaseModel):
    """Rules for one field."""

    model_config = ConfigDict(extra="forbid")
    type: FieldType | None = None
    required: bool = False
    nullable: bool = True
    min: float | None = None
    max: float | None = None
    min_length: int | None = None
    max_length: int | None = None
    regex: str | None = None
    allowed: list[Any] | None = None
    # date and datetime fields: how far a value may lie after, or before, the day of the check
    max_days_ahead: float | None = Field(default=None, ge=0)
    max_age_days: float | None = Field(default=None, ge=0)
    clean: list[str] = Field(default_factory=list)  # normalizer names, applied in order
    clean_options: dict[str, Any] = Field(default_factory=dict)
    severity: Severity = Severity.WARN
    coverage_hold_below_pct: float | None = None  # batch: hold when coverage falls below


class CrossRule(BaseModel):
    """A relation between fields, written in the safe expression subset."""

    model_config = ConfigDict(extra="forbid")
    id: str
    expr: str
    when: str | None = None
    severity: Severity = Severity.WARN
    message: str | None = None


class RowCountRule(BaseModel):
    """Row count against baseline median."""

    model_config = ConfigDict(extra="forbid")
    warn_pct: float = 20.0
    hold_pct: float = 50.0
    hold_above_pct: float | None = 900.0  # hold above ten times the baseline; null: never
    min_rows: int | None = None  # absolute floor; hold below


class CoverageRule(BaseModel):
    """Per-field coverage (non-null share) drop vs baseline, in percentage points."""

    model_config = ConfigDict(extra="forbid")
    warn_drop_points: float = 5.0
    hold_drop_points: float = 20.0


class DistributionRule(BaseModel):
    """Numeric PSI and categorical new-value share vs baseline."""

    model_config = ConfigDict(extra="forbid")
    psi_warn: float = 0.25
    psi_hold: float | None = None
    new_values_warn_pct: float = 10.0


class ChangedShareRule(BaseModel):
    """Share of records whose value hash differs from the previous run (same dedupe key)."""

    model_config = ConfigDict(extra="forbid")
    warn_above_pct: float = 50.0
    hold_above_pct: float | None = None
    warn_below_pct: float | None = None  # for sites that must change (e.g. news)
    ignore: list[str] = Field(default_factory=list)  # fields left out (a scrape time)
    # Share of this run's keys that the previous run did not have. Judged only for a feed
    # whose keys came back from run to run so far (not today's articles). ``null``: never.
    new_keys_warn_pct: float | None = 90.0
    new_keys_hold_pct: float | None = None


class UnitErrorRule(BaseModel):
    """A numeric field in another unit or scale than in the baseline.

    The median shifted by about x100 or x1000 (``ratios``, either way), or by ``shift_factor``
    or more whatever the number (prices times 10, or in another currency); and single values
    far outside what the baseline held (one price in ten times 100, which leaves the median
    where it was): the share of values above ``outlier_factor`` times the baseline's 95th
    percentile, or below its 5th percentile divided by that factor.

    ``fields`` not given: every field cleaned with the ``price`` normalizer and every number
    field whose name says money (``price``, ``sale_price``, ``cost``, ``amount``, ``fee``).
    ``fields: []`` turns the check off. ``shift_factor: null`` and ``outlier_factor: null``
    turn their part off. A hold for single values (``outlier_hold_pct``) counts the records
    the previous run had: values of records that are new in this run warn at most.
    """

    model_config = ConfigDict(extra="forbid")
    fields: list[str] | None = None
    ratios: list[float] = Field(default_factory=lambda: [100.0, 1000.0])
    tolerance_pct: float = 15.0
    severity: Severity = Severity.HOLD
    shift_factor: float | None = Field(default=5.0, gt=1.0)
    outlier_factor: float | None = Field(default=10.0, gt=1.0)
    outlier_warn_pct: float = 1.0
    outlier_hold_pct: float | None = 5.0


class ConstantRule(BaseModel):
    """A field that held different values in earlier runs and holds one value now."""

    model_config = ConfigDict(extra="forbid")
    min_distinct: int = Field(default=5, ge=2)  # distinct values the baseline must have had
    min_records: int = Field(default=5, ge=2)  # values the run must hold to be judged
    severity: Severity = Severity.HOLD


class CurrencyRule(BaseModel):
    """Currency field must agree with the currency parsed from a price field."""

    model_config = ConfigDict(extra="forbid")
    field: str
    value_field: str
    expected: list[str] | None = None
    hold_mismatch_pct: float = 1.0


class BatchRules(BaseModel):
    """Checks on the whole run against history."""

    model_config = ConfigDict(extra="forbid")
    row_count: RowCountRule = Field(default_factory=RowCountRule)
    coverage: CoverageRule = Field(default_factory=CoverageRule)
    distribution: DistributionRule = Field(default_factory=DistributionRule)
    changed_share: ChangedShareRule = Field(default_factory=ChangedShareRule)
    unit_error: UnitErrorRule = Field(default_factory=UnitErrorRule)
    constant: ConstantRule = Field(default_factory=ConstantRule)
    currency: CurrencyRule | None = None
    encoding_warn_pct: float = 1.0  # share of a field's text that looks mis-decoded
    # Share of a field's values that are a web page (``<!doctype html``, ``<html``, ``<head``,
    # ``<body``, ``<title``) where a value belongs: the scraper kept an error page as the
    # title. ``null``: never (a field that is meant to hold whole pages).
    # A field named for the page it keeps (``html``, ``body_html``, ``raw``) is not looked at.
    markup_warn_pct: float | None = 1.0
    # ``batch.old_copy``: the file equals an earlier run and not the last one. It must differ
    # from the last run in more than this share of its records: one price that went up for a
    # day and came back is no old copy. ``null``: never.
    old_copy_min_pct: float | None = Field(default=2.0, ge=0.0)
    duplicates_warn_pct: float = 1.0
    duplicates_hold_pct: float | None = None


class VerdictThresholds(BaseModel):
    """Run-level thresholds. Defaults: docs/architecture.md "Verdict logic"."""

    model_config = ConfigDict(extra="forbid")
    blocked_share_warn_pct: float = 2.0
    blocked_share_hold_pct: float = 20.0
    schema_invalid_warn_pct: float = 1.0
    schema_invalid_hold_pct: float = 5.0
    flagged_warn_pct: float = 5.0
    # Records that break a rule (a finding of severity warn or hold; a duplicate is none).
    # One such record warns, as it always did; above this share the run is held, because a
    # file in which every price is above its ``max`` was published with a warning. ``null``
    # turns the hold off.
    rule_break_hold_pct: float | None = 20.0
    monitor_errors_warn: int = 1
    min_usable_records: int = 1


class DataRules(BaseModel):
    """The whole rules.yml."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    schema_version: int = 1
    name: str = "default"
    key: list[str] = Field(default_factory=list)  # dedupe key fields
    json_schema: str | dict[str, Any] | None = Field(default=None, alias="schema")
    fields: dict[str, FieldRule] = Field(default_factory=dict)
    cross: list[CrossRule] = Field(default_factory=list)
    batch: BatchRules = Field(default_factory=BatchRules)
    verdict: VerdictThresholds = Field(default_factory=VerdictThresholds)
    keep_values: int = Field(default=3, ge=0)  # values kept per finding for the report

    @classmethod
    def from_model(cls, model: type[BaseModel], **values: Any) -> DataRules:
        """Rules whose JSON Schema is built from a Pydantic model (other keys as keywords)."""
        rules = cls.model_validate({**values, "schema": model.model_json_schema()})
        validate_data_rules(rules)
        return rules


_MONEY_WORDS = frozenset(
    {"price", "prices", "cost", "costs", "amount", "fee", "fees", "fare", "salary", "msrp", "rrp"}
)
_NAME_PART_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Za-z][a-z]*")  # sale_price, shippingCost


def unit_fields(rules: DataRules) -> list[str]:
    """The fields checked for a unit or scale error when the rules do not name them.

    Every field cleaned with the ``price`` normalizer, and every number field whose name
    says money (``price``, ``sale_price``, ``shippingCost``, ``amount``): a price that comes
    as a JSON number needs no cleaner. Other numbers (a rating, a stock level, a
    temperature) move by more between two runs than a price does, and are named by hand.
    """
    out = []
    for name, f in rules.fields.items():
        money = f.type in ("number", "integer") and any(
            part.lower() in _MONEY_WORDS for part in _NAME_PART_RE.findall(name)
        )
        if "price" in f.clean or money:
            out.append(name)
    return out


def rule_notes(rules: DataRules) -> list[str]:
    """What is valid in a rules file and still checks nothing: for ``rules validate``.

    A name under ``key``, ``batch.unit_error.fields``, ``batch.changed_share.ignore`` or
    ``batch.currency`` that is no field of the rules (a misspelling switches the check off
    without a word), number fields of which none is checked for a unit error, and a
    row-count limit that no run can cross.
    """
    notes: list[str] = []
    known = set(rules.fields)
    schema = rules.json_schema
    if isinstance(schema, dict) and isinstance(schema.get("properties"), dict):
        known |= set(schema["properties"])
    named: list[tuple[str, list[str]]] = [
        ("key", rules.key),
        ("batch.unit_error.fields", rules.batch.unit_error.fields or []),
        ("batch.changed_share.ignore", rules.batch.changed_share.ignore),
    ]
    if rules.batch.currency is not None:
        cur = rules.batch.currency
        named.append(("batch.currency", [cur.field, cur.value_field]))
    if known:
        for where, names in named:
            for name in names:
                if name not in known:
                    notes.append(
                        f"{where} names {name!r}, which is no field under `fields`: if no "
                        "record has it, this checks nothing"
                    )
    numbers = [n for n, f in rules.fields.items() if f.type in ("number", "integer")]
    if rules.batch.unit_error.fields is None and numbers and not unit_fields(rules):
        notes.append(
            f"batch.unit_error checks no field: none is cleaned with `price`, and no number "
            f"field ({', '.join(numbers[:5])}) is named for money. A field that holds prices "
            "goes under batch.unit_error.fields"
        )
    rc = rules.batch.row_count
    if rc.hold_pct >= 100:
        notes.append(
            f"batch.row_count.hold_pct is {rc.hold_pct:g}: rows cannot fall by more than "
            "100%, so no fall in rows is ever held"
        )
    if rc.warn_pct >= 100:
        notes.append(
            f"batch.row_count.warn_pct is {rc.warn_pct:g}: rows cannot fall by more than "
            "100%, so no fall in rows is ever warned about"
        )
    return notes


def load_data_rules(path: Path | str) -> DataRules:
    """Load and validate a rules.yml; resolves a relative ``schema`` path against the file.

    The JSON Schema file (JSON or YAML) is read and stored on ``json_schema`` as a dict.
    Unknown keys, unknown normalizers, invalid regexes, invalid JSON Schemas and cross-rule
    expressions outside the safe subset all raise ``RulesError``.
    """
    path = Path(path)
    try:
        raw = _yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RulesError(f"cannot read rules file {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RulesError(f"rules file {path} is not UTF-8 text (save it as UTF-8)") from exc
    except yaml.YAMLError as exc:
        raise RulesError(f"rules file {path} is not valid YAML: {exc}") from exc
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise RulesError(f"rules file {path} must contain a mapping")
    schema = raw.get("schema")
    if isinstance(schema, str):
        schema_path = Path(schema)
        if not schema_path.is_absolute():
            schema_path = path.parent / schema_path
        raw["schema"] = _read_schema(schema_path)
    try:
        rules = DataRules.model_validate(raw)
    except ValidationError as exc:
        errs = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:10]]
        raise RulesError(f"invalid rules file {path}: " + "; ".join(errs)) from exc
    validate_data_rules(rules, where=str(path))
    return rules


def _read_schema(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RulesError(f"cannot read JSON Schema {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RulesError(f"JSON Schema {path} is not UTF-8 text (save it as UTF-8)") from exc
    try:
        data = json.loads(text) if path.suffix == ".json" else _yaml.safe_load(text)
    except (ValueError, yaml.YAMLError) as exc:
        raise RulesError(f"JSON Schema {path} cannot be parsed: {exc}") from exc
    if not isinstance(data, dict):
        raise RulesError(f"JSON Schema {path} must be an object")
    return data


def validate_data_rules(rules: DataRules, *, where: str = "rules") -> None:
    """Check what pydantic cannot: schema, regexes, normalizer names, expressions."""
    if rules.schema_version != 1:
        raise RulesError(f"{where}: unsupported schema_version {rules.schema_version}")
    if isinstance(rules.json_schema, str):
        raise RulesError(f"{where}: schema path {rules.json_schema!r} was not loaded")
    if rules.json_schema is not None:
        try:
            Draft202012Validator.check_schema(rules.json_schema)
        except SchemaError as exc:
            raise RulesError(f"{where}: invalid JSON Schema: {exc.message}") from exc
    for name, field in rules.fields.items():
        unknown = [n for n in field.clean if n not in KNOWN_NORMALIZERS]
        if unknown:
            raise RulesError(f"{where}: field {name}: unknown normalizer(s) {unknown}")
        if field.regex is not None:
            try:
                re.compile(field.regex)
            except re.error as exc:
                raise RulesError(f"{where}: field {name}: bad regex: {exc}") from exc
        if (field.max_days_ahead is not None or field.max_age_days is not None) and (
            field.type not in ("date", "datetime")
        ):
            raise RulesError(
                f"{where}: field {name}: max_days_ahead and max_age_days need "
                "type: date or type: datetime"
            )
        zone = field.clean_options.get("assume_tz")
        if zone is not None and str(zone).upper() not in ("Z", "UTC", "GMT", "UT"):
            try:
                ZoneInfo(str(zone))
            except (KeyError, ValueError, OSError) as exc:
                # Windows has no time zone data of its own: without the tzdata package
                # every date would be flagged, and nothing would say why.
                raise RulesError(
                    f"{where}: field {name}: assume_tz {zone!r} is not a time zone this "
                    "Python knows (check the name; on Windows: pip install tzdata)"
                ) from exc
    seen: set[str] = set()
    for rule in rules.cross:
        if rule.id in seen:
            raise RulesError(f"{where}: duplicate cross rule id {rule.id}")
        seen.add(rule.id)
        compile_expr(rule.expr)
        if rule.when is not None:
            compile_expr(rule.when)
