"""Made-up scraper output files with a known truth, for the publish gate.

The good file is a price feed of 400 products that changes a little every day. A bad file is
that feed with one or two named defects. Every case says which rules the user wrote
(``rules``), what the history holds (``history``) and the file format, and comes from
``pairs.all_pairs`` with a fixed seed. The files are written to a directory the caller gives;
nothing is read from the network.
"""

from __future__ import annotations

import csv
import gzip
import itertools
import json
import random
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .pairs import all_pairs
from .text import LANGS

SEED = 1223
S = "https" + "://"
ROWS = 400
BIG_ROWS = 1_000_000
HISTORY_DAYS = 4  # earlier runs in a history; the file under test is the day after
TODAY = date(2026, 12, 23)  # the day the file under test claims to be from
COLUMNS = ("sku", "title", "brand", "category", "price", "currency", "in_stock", "url",
           "scraped_at")  # fmt: skip

DEFECTS = (
    "half_rows", "empty_column", "price_x100", "constant", "renamed", "duplicates",
    "future_dates", "yesterday_rows", "currency_changed", "encoding_broke", "one_row", "no_row",
    "million_rows",
)  # fmt: skip
# The order defects are applied in when a file has two: rows first, then values, then names.
_ORDER = (
    "yesterday_rows", "million_rows", "half_rows", "one_row", "no_row", "duplicates",
    "price_x100", "constant", "currency_changed", "empty_column", "future_dates",
    "encoding_broke", "renamed",
)  # fmt: skip
# Pairs that cannot be in one file: one defect leaves nothing for the other to act on.
_ROWLESS = {"no_row"}
_VALUE_DEFECTS = {
    "empty_column", "price_x100", "constant", "future_dates", "yesterday_rows",
    "currency_changed", "encoding_broke", "duplicates", "half_rows", "one_row", "million_rows",
}  # fmt: skip
_ONE_ROW_EXCLUDES = {"duplicates", "half_rows", "constant", "million_rows", "no_row"}

GOOD_KINDS = (
    "next_day", "busy_day", "sale", "growth", "shrink", "reordered", "extra_column", "quoted",
    "bom", "gzip",
)  # fmt: skip
HISTORIES = ("first", "steady", "flawed")  # no earlier run; good days; days with a small flaw
RULES = ("none", "quickstart", "full")
FORMATS = ("csv", "jsonl")

# What names the cause of each defect in a run's findings (check ids) or verdict reasons.
NAMED_BY: dict[str, tuple[str, ...]] = {
    "half_rows": ("batch.row_count",),
    "empty_column": ("batch.coverage", "field.required", "batch.numeric_share"),
    "price_x100": ("batch.unit_error", "field.range"),
    "constant": ("batch.constant",),
    "renamed": ("batch.coverage", "field.required", "batch.columns"),
    "duplicates": ("batch.duplicates",),
    "future_dates": ("field.date", "field.range", "cross."),
    "yesterday_rows": ("batch.changed_share",),
    "currency_changed": ("batch.currency", "field.allowed", "batch.distribution.categorical"),
    "encoding_broke": ("clean.mojibake", "batch.encoding", "read error"),
    "one_row": ("batch.row_count",),
    "no_row": ("usable record", "batch.row_count", "read error"),
    "million_rows": ("batch.row_count",),
}

RULES_TEXT: dict[str, str] = {
    # A user who wrote no rules at all.
    "none": "schema_version: 1\nname: feed\n",
    # The rules of the README's quick start.
    "quickstart": (
        "schema_version: 1\n"
        "name: feed\n"
        "key: [url]\n"
        "fields:\n"
        "  title: {type: string, required: true, clean: [whitespace, html_entities]}\n"
        "  price: {type: number, required: true, min: 0, clean: [price]}\n"
        "  url:   {type: url, required: true, clean: [url]}\n"
    ),
    # Every protection docs/architecture.md section 7 shows, written for this feed.
    "full": (
        "schema_version: 1\n"
        "name: feed\n"
        "key: [sku]\n"
        "fields:\n"
        "  sku: {type: string, required: true, severity: hold}\n"
        "  title:\n"
        "    type: string\n"
        "    required: true\n"
        "    min_length: 1\n"
        "    clean: [whitespace, html_entities, mojibake]\n"
        "  price:\n"
        "    type: number\n"
        "    required: true\n"
        "    min: 0\n"
        "    max: 100000\n"
        "    clean: [price]\n"
        "    severity: hold\n"
        "    coverage_hold_below_pct: 95\n"
        "  currency: {type: string, required: true, allowed: [USD]}\n"
        "  url: {type: url, required: true, clean: [url]}\n"
        "  scraped_at: {type: date, required: true, max_days_ahead: 1}\n"
        "batch:\n"
        "  row_count: {warn_pct: 20, hold_pct: 50, min_rows: 10}\n"
        "  coverage: {warn_drop_points: 5, hold_drop_points: 20}\n"
        "  distribution: {psi_warn: 0.25, new_values_warn_pct: 10}\n"
        "  changed_share: {warn_above_pct: 50, warn_below_pct: 1, ignore: [scraped_at]}\n"
        "  unit_error: {fields: [price], ratios: [100, 1000], tolerance_pct: 15, severity: hold}\n"
        "  currency: {field: currency, value_field: price, expected: [USD], "
        "hold_mismatch_pct: 1}\n"
        "  duplicates_warn_pct: 1\n"
    ),
}


@dataclass
class FileCase:
    """One file with a known truth, and the setting it is checked in."""

    id: str
    good: bool
    kind: str  # a good kind, or the defect names joined with "+"
    defects: tuple[str, ...]
    history: str
    rules: str
    fmt: str
    variant: int
    factors: dict[str, Any] = field(default_factory=dict)


Row = dict[str, Any]


def _rng(*parts: object) -> random.Random:
    return random.Random(":".join(str(p) for p in (SEED, *parts)))


def _catalog() -> list[Row]:
    rng = _rng("catalog")
    langs = list(LANGS.values())
    brands = ("Northwind", "Kestrel", "Alder & Pine", "Måne", "Señal", "Übersee", "Lumière")
    cats = ("jackets", "knitwear", "shoes", "bags", "shirts", "trousers")
    rows: list[Row] = []
    for i in range(ROWS):
        lang = langs[i % len(langs)]
        title = f"{rng.choice(lang.nouns)} {rng.choice(lang.words)} {rng.choice(lang.words)}"
        rows.append(
            {
                "sku": f"SKU-{10000 + i}",
                "title": title,
                "brand": rng.choice(brands),
                "category": rng.choice(cats),
                "price": round(rng.lognormvariate(3.6, 0.7), 2),
                "currency": "USD",
                "in_stock": rng.random() < 0.85,
                "url": f"{S}shop.test/p/{10000 + i}",
                "scraped_at": "",
            }
        )
    return rows


def day_rows(day: int, *, blemish: bool = False) -> list[Row]:
    """The good feed as of ``day`` (0 is the first day of a history).

    About 8% of the prices move a little every day, and a few products come and go.
    ``blemish`` leaves two titles empty, as a feed with a small standing flaw has them.
    """
    rows = [dict(r) for r in _catalog()]
    for d in range(1, day + 1):
        rng = _rng("day", d)
        for r in rows:
            if rng.random() < 0.08:
                r["price"] = round(max(1.0, r["price"] * rng.uniform(0.95, 1.05)), 2)
            if rng.random() < 0.02:
                r["in_stock"] = not r["in_stock"]
    stamp = (TODAY - timedelta(days=HISTORY_DAYS - day)).isoformat()
    rng = _rng("gone", day)
    rows = [r for r in rows if rng.random() >= 0.01]  # about 1% are off the site that day
    for r in rows:
        r["scraped_at"] = stamp
    if blemish:
        for r in rows[7:9]:
            r["title"] = ""
    return rows


# --- defects -------------------------------------------------------------------------------


def _apply(name: str, rows: list[Row], prev: list[Row], v: int, big: int) -> list[Row]:
    rng = _rng("defect", name, v)
    if name == "yesterday_rows":
        stamp = rows[0]["scraped_at"] if rows else TODAY.isoformat()
        return [{**r, "scraped_at": stamp} for r in prev] if prev else rows
    if name == "million_rows":
        out: list[Row] = []
        for k in itertools.count():
            for r in rows:
                if len(out) >= big:
                    return out
                out.append({**r, "sku": f"{r['sku']}-{k}", "url": f"{r['url']}?v={k}"})
            if not rows:
                return out
    if name == "half_rows":
        return rows[: len(rows) // 2] if v == 0 else [r for r in rows if rng.random() < 0.5]
    if name == "one_row":
        return rows[:1]
    if name == "no_row":
        return []
    if name == "duplicates":
        if v == 0:
            return rows + [dict(r) for r in rows]
        return rows + [dict(r) for r in rows if rng.random() < 0.3]
    for r in rows:
        if name == "price_x100" and r.get("price") is not None:
            r["price"] = round(r["price"] * 100) if v else round(r["price"] * 100, 2)
        elif name == "constant":
            if v == 0:
                r["price"] = 9.99
            else:
                r["title"] = "Product"
        elif name == "currency_changed":
            r["currency"] = "EUR"
            if v == 0 and r.get("price") is not None:
                r["price"] = round(r["price"] * 0.92, 2)
        elif name == "empty_column":
            r["price" if v == 0 else "brand"] = None
        elif name == "future_dates":
            if v == 0 or rng.random() < 0.1:
                r["scraped_at"] = "2099-01-01" if v == 0 else "2098-06-30"
        elif name == "encoding_broke" and v == 0:
            for col in ("title", "brand"):
                if isinstance(r.get(col), str):
                    r[col] = r[col].encode("utf-8").decode("cp1252", errors="replace")
        elif name == "renamed":
            old, new = ("price", "cost") if v == 0 else ("title", "name")
            if old in r:
                r[new] = r.pop(old)
    return rows


def _good_rows(kind: str, rows: list[Row], v: int) -> list[Row]:
    rng = _rng("good", kind, v)
    if kind == "busy_day":
        for r in rows:
            if rng.random() < 0.4:
                r["price"] = round(r["price"] * rng.uniform(0.97, 1.03), 2)
    elif kind == "sale":
        for r in rows:
            if rng.random() < 0.2:
                r["price"] = round(r["price"] * 0.8, 2)
    elif kind == "growth":
        new = [
            {**r, "sku": f"SKU-N{i}", "url": f"{S}shop.test/p/n{i}",
             "price": round(r["price"] * rng.uniform(0.7, 1.3), 2)}
            for i, r in enumerate(rows[: len(rows) * 8 // 100])
        ]  # fmt: skip
        rows = rows + new
    elif kind == "shrink":
        rows = [r for r in rows if rng.random() >= 0.08]
    elif kind == "reordered":
        rng.shuffle(rows)
        rows = [dict(reversed(list(r.items()))) for r in rows]
    elif kind == "extra_column":
        for r in rows:
            r["rating"] = round(rng.uniform(3.0, 5.0), 1)
    elif kind == "quoted":
        for r in rows:
            if rng.random() < 0.3:
                r["title"] = f'{r["title"]}, "{r["brand"]}" edition\nline two; 5,5 cm'
    return rows


# --- writing -------------------------------------------------------------------------------


def _cell(value: Any, symbol: bool, name: str) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if name == "price" and symbol and value is not None:
        return f"${value:,.2f}"
    return "" if value is None else value


def write_rows(
    path: Path, rows: list[Row], *, fmt: str, symbol: bool = False, encoding: str = "utf-8",
    bom: bool = False, columns: tuple[str, ...] | None = None,
) -> Path:  # fmt: skip
    """Write rows as CSV or JSONL (``.gz`` in the name compresses)."""
    names = list(columns or (list(rows[0]) if rows else COLUMNS))
    for r in rows[:50]:
        names += [k for k in r if k not in names]
    path.parent.mkdir(parents=True, exist_ok=True)
    enc = "utf-8-sig" if bom else encoding
    opener: Any = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding=enc, newline="", errors="replace") as fh:
        if fmt == "csv":
            writer = csv.writer(fh)
            writer.writerow(names)
            for r in rows:
                writer.writerow([_cell(r.get(n), symbol, n) for n in names])
        else:
            for r in rows:
                out = {k: (_cell(v, True, k) if symbol and k == "price" else v)
                       for k, v in r.items()}  # fmt: skip
                fh.write(json.dumps(out, ensure_ascii=False) + "\n")
    return path


def file_name(case: FileCase) -> str:
    """The name of the file under test (the extension tells scrapewatch the format)."""
    gz = ".gz" if case.kind == "gzip" else ""
    return f"feed.{case.fmt}{gz}"


def build_file(case: FileCase, directory: Path, *, big: int = BIG_ROWS) -> Path:
    """Write the file a case is about and return its path."""
    blemish = case.history == "flawed"
    rows = day_rows(HISTORY_DAYS, blemish=blemish)
    prev = day_rows(HISTORY_DAYS - 1, blemish=blemish) if case.history != "first" else []
    symbol = case.variant == 1 and case.rules != "none"
    encoding, bom = "utf-8", False
    columns: tuple[str, ...] | None = None
    if case.good:
        rows = _good_rows(case.kind, rows, case.variant)
        bom = case.kind == "bom"
    else:
        for name in _ORDER:
            if name in case.defects:
                rows = _apply(name, rows, prev, case.variant, big)
        if "encoding_broke" in case.defects and case.variant == 1:
            encoding = "cp1252"  # the bytes of another encoding in a file read as UTF-8
        if not rows:
            columns = COLUMNS
            if "renamed" in case.defects:
                columns = tuple("cost" if c == "price" else c for c in COLUMNS)
    path = directory / file_name(case)
    if not rows and case.variant == 1 and "renamed" not in case.defects:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")  # no header either
        return path
    return write_rows(path, rows, fmt=case.fmt, symbol=symbol, encoding=encoding, bom=bom,
                      columns=columns)  # fmt: skip


def history_files(case: FileCase, directory: Path) -> Iterator[Path]:
    """The files of the earlier days, oldest first (none for a first run)."""
    if case.history == "first":
        return
    symbol = case.variant == 1 and case.rules != "none"
    for day in range(HISTORY_DAYS):
        rows = day_rows(day, blemish=case.history == "flawed")
        yield write_rows(directory / f"day{day}" / f"feed.{case.fmt}", rows, fmt=case.fmt,
                         symbol=symbol)  # fmt: skip


def history_key(case: FileCase) -> tuple[str, str, str, int]:
    """Cases with the same key share one history (it is built once and copied)."""
    return (case.history, case.rules, case.fmt, case.variant if case.rules != "none" else 0)


# --- cases ---------------------------------------------------------------------------------


def _defect_values() -> tuple[str, ...]:
    values = list(DEFECTS)
    for a, b in itertools.combinations(DEFECTS, 2):
        pair = {a, b}
        if pair & _ROWLESS and pair & _VALUE_DEFECTS:
            continue  # no rows: nothing carries the second defect
        if "one_row" in pair and pair & _ONE_ROW_EXCLUDES:
            continue
        if pair == {"half_rows", "million_rows"}:
            continue
        values.append(f"{a}+{b}")
    return tuple(values)


BAD_FACTORS: dict[str, tuple[Any, ...]] = {
    "defects": _defect_values(),
    "history": HISTORIES,
    "rules": RULES,
    "fmt": FORMATS,
    "variant": (0, 1),
}
GOOD_FACTORS: dict[str, tuple[Any, ...]] = {
    "kind": GOOD_KINDS,
    "history": HISTORIES,
    "rules": RULES,
    "fmt": FORMATS,
    "variant": (0, 1),
}


def _valid(case: Mapping[str, Any]) -> bool:
    # A feed with a standing flaw (two empty titles) is only a flaw under rules that ask
    # for a title.
    if case.get("history") == "flawed" and case.get("rules") == "none":
        return False
    defects = str(case.get("defects", ""))
    if "million_rows" in defects:
        # A million rows take a while to check: once per pair, in one setting.
        if case.get("history", "steady") != "steady" or case.get("variant", 0) != 0:
            return False
        if case.get("fmt", "csv") != "csv":
            return False
        if "+" in defects and case.get("rules", "full") != "full":
            return False
    return True


def bad_cases(seed: int = SEED) -> list[FileCase]:
    """Every bad file: each defect alone and each pair of defects, in every setting pairwise."""
    out = []
    for i, c in enumerate(all_pairs(BAD_FACTORS, seed=seed + 2, valid=_valid)):
        defects = tuple(c["defects"].split("+"))
        out.append(
            FileCase(
                id=f"file-bad-{i:04d}",
                good=False,
                kind=c["defects"],
                defects=defects,
                history=c["history"],
                rules=c["rules"],
                fmt=c["fmt"],
                variant=c["variant"],
                factors=dict(c),
            )
        )
    return out


def good_cases(seed: int = SEED) -> list[FileCase]:
    """Every good file, in every setting pairwise."""
    out = []
    for i, c in enumerate(all_pairs(GOOD_FACTORS, seed=seed + 3, valid=_valid)):
        out.append(
            FileCase(
                id=f"file-good-{i:04d}",
                good=True,
                kind=c["kind"],
                defects=(),
                history=c["history"],
                rules=c["rules"],
                fmt=c["fmt"],
                variant=c["variant"],
                factors=dict(c),
            )
        )
    return out


def all_cases(seed: int = SEED) -> list[FileCase]:
    """Good files, then bad files."""
    return good_cases(seed) + bad_cases(seed)
