"""Build every README visual from the committed December run (docs/readme-plan.md).

    PW_CHROMIUM_PATH=/opt/pw-browsers/chromium uv run --group visual python scripts/visuals/build.py

Reads only committed files under ``checks/results/<RUN>/`` and writes:

* docs/images/hero.svg       the held run, step by step (animated)
* docs/images/terminal.svg   ``scrapewatch check``: run 3 passes, run 4 is held (animated)
* docs/images/pipeline.svg   what scrapewatch does between a scraper and its output (animated)
* docs/images/report.png     the HTML report of the held run, framed, at 2x
* assets/social-preview.png  1280 x 640 for the repository's social preview

Every number and line comes from the run's files; nothing is typed in by hand.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import svgkit as k
from browser import browser

ROOT = k.ROOT
RUN = "2026-12-08-benchmark"
RESULTS = ROOT / "checks" / "results" / RUN
HELD = RESULTS / "benchmarks" / "output" / "held"
IMAGES = ROOT / "docs" / "images"
ASSETS = ROOT / "assets"
W = 1000
PAD = 40
DASH = "\u2013"  # en dash for page ranges


# --- data -------------------------------------------------------------------------------
def held() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((HELD / "results.json").read_text("utf-8"))
    return data


def cost3(value: float) -> str:
    """A small amount with three significant figures: 0.000183."""
    return f"${value:.3g}" if value >= 0.001 else "$" + f"{value:.2e}".replace("e-0", "e-")


def money(value: float) -> str:
    """Three significant figures without exponent notation."""
    digits = max(3 - 1 - int(f"{value:e}".split("e")[1]), 0)
    return f"${value:.{digits}f}"


def day(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def cli_blocks() -> list[tuple[str, list[str]]]:
    """(command, output lines) of each ``scrapewatch check`` in the run's log.txt."""
    blocks: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None
    for line in (RESULTS / "log.txt").read_text("utf-8").splitlines():
        if line.startswith("$ "):
            current = (line[2:], []) if line.startswith("$ scrapewatch check ") else None
            if current is not None:
                blocks.append(current)
        elif current is not None and line.strip():
            current[1].append(line)
    return blocks


# --- hero --------------------------------------------------------------------------------
def hero() -> tuple[str, str]:
    data = held()
    runs = data["runs"]
    good, bad = runs[2], runs[3]
    empty = [p for p in bad["page_rows"] if p.get("status") == 200 and p["quotes"] == 0]
    first_empty = empty[0]
    page_no = re.search(r"/page/(\d+)/", first_empty["url"])
    assert page_no is not None
    reason = bad["reasons"][0]
    when = day(bad["started_at"])

    c = k.Canvas(W, 860, title="", desc="", duration=9.0)
    c.add(
        c.text(
            PAD,
            78,
            "A real run, caught and held",
            size=40,
            weight=800,
            fill=k.HEAD,
            bg=k.CANVAS,
            heading=True,
        )
    )
    c.add(c.text(PAD, 124, f"{data['site']} · {when}", size=30, fill=k.MUTED, bg=k.CANVAS))

    steps: list[tuple[float, str, str, str, list[tuple[str, str | None]]]] = [
        (
            0.3,
            k.GOOD,
            k.CARD,
            f"Runs 1{DASH}3: pages {good['pages'].replace('-', DASH)}, {good['records']} quotes",
            [
                ("PASS", k.GOOD_TINT),
                (f"published, {good['live_file_records_after']} records", None),
            ],
        ),
        (
            2.1,
            k.CHANGE,
            k.CHANGE_TINT,
            f"Run 4, pages {bad['pages'].replace('-', DASH)}: page {page_no.group(1)} answers"
            f" {first_empty['status']}",
            [(f"“{first_empty['title']}”, 0 quotes", None)],
        ),
        (
            3.9,
            k.CHANGE,
            k.CARD,
            f"Caught: {bad['usable_records']} records, not {good['usable_records']}",
            [
                ("HOLD", k.CHANGE_TINT),
                (reason.split(" is ")[1].rstrip(".") if " is " in reason else reason, None),
            ],
        ),
        (
            5.7,
            k.GOOD,
            k.CARD,
            f"Live file keeps run 3: {bad['live_file_records_after']} quotes",
            [(f"{money(bad['cost_per_1000_usable_records'])} per 1,000 usable records", None)],
        ),
    ]
    y = 168
    card_h = 142
    for at, mark, fill, line1, line2 in steps:
        cls = c.appear(at)
        # A faint outline holds the card's place until it appears, so no frame is empty.
        c.add(
            f'<rect x="{PAD}" y="{y}" width="{W - 2 * PAD}" height="{card_h}" rx="{k.RADIUS}" '
            f'fill="none" stroke="{k.BORDER}" stroke-width="2" stroke-dasharray="8 8"/>'
        )
        parts = [c.card(PAD, y, W - 2 * PAD, card_h, fill=fill)]
        parts.append(f'<rect x="{PAD}" y="{y}" width="10" height="{card_h}" rx="5" fill="{mark}"/>')
        parts.append(c.text(PAD + 36, y + 56, line1, size=30, weight=700, fill=k.HEAD, bg=fill))
        x = PAD + 36
        for label, tint in line2:
            if tint is not None:
                bw = 24 + len(label) * 21
                parts.append(
                    f'<rect x="{x}" y="{y + 78}" width="{bw}" height="46" rx="10" fill="{tint}"/>'
                )
                parts.append(
                    c.text(
                        x + bw / 2,
                        y + 112,
                        label,
                        size=30,
                        weight=800,
                        fill=k.HEAD,
                        bg=tint,
                        anchor="middle",
                    )
                )
                x += bw + 16
            else:
                parts.append(c.text(x, y + 112, label, size=30, fill=k.BODY, bg=fill))
        c.group(parts, cls)
        y += card_h + 18
    note = c.appear(6.6)
    c.group(
        [
            c.text(
                PAD,
                y + 34,
                f"Cost at an assumed $0.80/GB; run 3 cost "
                f"{money(good['cost_per_1000_usable_records'])}.",
                size=30,
                fill=k.MUTED,
                bg=k.CANVAS,
            )
        ],
        note,
    )
    c.height = y + 70
    c.title = "scrapewatch catches a real run whose pages look fine but hold no data"
    c.desc = (
        f"Recorded run on {data['site']}, {when}. Runs 1 to 3 scrape pages {good['pages']}, "
        f"find {good['records']} quotes and pass; the output is published. Run 4 asks for "
        f"pages {bad['pages']}; from page {page_no.group(1)} on, pages answer HTTP "
        f"{first_empty['status']} with the usual title and no quotes. scrapewatch counts "
        f"{bad['usable_records']} records against a baseline of {good['usable_records']} and "
        f"holds the run: {reason} The live file keeps run 3's {bad['live_file_records_after']} "
        f"quotes. Cost per 1,000 usable records: {money(bad['cost_per_1000_usable_records'])} "
        f"in run 4 and {money(good['cost_per_1000_usable_records'])} in run 3, at an assumed "
        f"$0.80 per GB."
    )
    return c.render(), c.desc


# --- terminal ----------------------------------------------------------------------------
COLS = 46


def _wrap(line: str) -> list[str]:
    return textwrap.wrap(line, COLS, subsequent_indent="  ", break_on_hyphens=False) or [""]


def terminal() -> tuple[str, str]:
    blocks = cli_blocks()
    passed = [b for b in blocks if "PASS" in " ".join(b[1])]
    held_ = [b for b in blocks if "HOLD" in " ".join(b[1])]
    p_cmd, p_out = passed[-1]
    h_cmd, h_out = held_[-1]
    size = 30
    line_h = 42
    x0 = PAD + 32
    top = 124

    def lines(cmd: str, out: list[str]) -> list[tuple[str, str, int, str]]:
        rows = [(part, k.ACCENT, 600, k.CARD) for part in _wrap("$ " + cmd)]
        for raw in out:
            verdict = raw.startswith("scrapewatch ·")
            tint = (k.CHANGE_TINT if "HOLD" in raw else k.GOOD_TINT) if verdict else k.CARD
            for part in _wrap(raw):
                rows.append((part, k.HEAD if verdict else k.BODY, 600 if verdict else 400, tint))
        return rows

    rows = [*lines(p_cmd, p_out), ("", k.BODY, 400, k.CARD), *lines(h_cmd, h_out)]
    first_hold = len(lines(p_cmd, p_out)) + 1
    visible = len(rows) - first_hold  # the final frame starts at the held run's command
    height = top + visible * line_h + 24
    c = k.Canvas(W, height + 2 * PAD, title="", desc="", duration=10.0)
    c.add(c.card(PAD, PAD, W - 2 * PAD, height))
    c.add(f'<path d="M{PAD} {PAD + 64}H{W - PAD}" stroke="{k.BORDER}" stroke-width="2"/>')
    for i in range(3):
        c.add(f'<circle cx="{PAD + 34 + i * 28}" cy="{PAD + 32}" r="8" fill="{k.BORDER}"/>')
    c.add(
        c.text(
            W / 2, PAD + 44, "scrapewatch check", size=30, weight=700, fill=k.MUTED, anchor="middle"
        )
    )
    clip_top = PAD + 92
    c.add(
        f'<clipPath id="screen"><rect x="{PAD}" y="{clip_top}" width="{W - 2 * PAD}" '
        f'height="{height - (clip_top - PAD) - 8}"/></clipPath>'
    )
    # When each line appears: the passing run types out first, the held run after a pause.
    # The last line appears by 7.6 s, so the final frame holds over 2 s of the 10 s loop.
    pass_step = min(0.22, 3.2 / max(first_hold - 1, 1))
    hold_step = min(0.26, 3.6 / max(len(rows) - first_hold - 1, 1))
    times = []
    for i in range(len(rows)):
        if i < first_hold:
            times.append(0.2 + i * pass_step)
        else:
            times.append(4.0 + (i - first_hold) * hold_step)
    parts = []
    for i, (text, colour, weight, bg) in enumerate(rows):
        if not text:
            continue
        y = PAD + top + i * line_h
        bar = (
            f'<rect x="{x0 - 14}" y="{y - 31}" width="{W - 2 * PAD - 2 * (x0 - PAD) + 28}" '
            f'height="42" rx="8" fill="{bg}"/>'
            if bg != k.CARD
            else ""
        )
        el = c.text(x0, y, text, size=size, weight=weight, fill=colour, bg=bg, mono=True)
        parts.append(f'<g class="{c.appear(times[i], fade=0.1)}">{bar}{el}</g>')
    # The screen scrolls one line up whenever a new line would fall below the window.
    scroll = [(0.0, "transform:translateY(0px)")]
    for i in range(visible, len(rows)):
        shift = (i - visible + 1) * line_h
        scroll.append((times[i] - 0.05, f"transform:translateY({-shift + line_h}px)"))
        scroll.append((times[i], f"transform:translateY({-shift}px)"))
    inner = c.anim(scroll) if len(scroll) > 1 else ""
    c.add(f'<g clip-path="url(#screen)"><g class="{inner}">' + "".join(parts) + "</g></g>")
    c.title = "scrapewatch check: a run that passes, then a run that is held"
    c.desc = (
        "Terminal output of scrapewatch check from the recorded run "
        f"{RUN} (checks/results/{RUN}/log.txt). First: "
        + " / ".join(p_out)
        + " Then: "
        + " / ".join(h_out)
    )
    return c.render(), c.desc


# --- pipeline ----------------------------------------------------------------------------
def _logo(name: str, x: float, y: float, size: float, colour: str) -> str:
    scale = size / 24
    return (
        f'<path transform="translate({x:g} {y:g}) scale({scale:g})" fill="{colour}" '
        f'd="{k.icon_path(name)}"/>'
    )


def pipeline() -> tuple[str, str]:
    c = k.Canvas(W, 1100, title="", desc="", duration=8.0)
    c.add(
        c.text(
            PAD,
            78,
            "Between your scraper and your data",
            size=40,
            weight=800,
            fill=k.HEAD,
            bg=k.CANVAS,
            heading=True,
        )
    )
    # source
    y = 118
    c.add(c.card(PAD, y, W - 2 * PAD, 150))
    c.add(_logo("python", PAD + 30, y + 30, 40, "#3776AB"))
    c.add(_logo("scrapy", PAD + 82, y + 30, 40, "#60A839"))
    c.add(c.text(PAD + 140, y + 62, "Your scraper", size=30, weight=800, fill=k.HEAD))
    c.add(
        c.text(
            PAD + 30,
            y + 118,
            "httpx · requests · Playwright · Scrapy · Crawlee",
            size=30,
            fill=k.BODY,
        )
    )

    # arrow
    def arrow(y0: float) -> None:
        c.add(
            f'<path d="M{W / 2} {y0}V{y0 + 38}" stroke="{k.ACCENT}" stroke-width="4"/>'
            f'<path d="M{W / 2 - 12} {y0 + 28}L{W / 2} {y0 + 44}L{W / 2 + 12} {y0 + 28}" '
            f'fill="none" stroke="{k.ACCENT}" stroke-width="4"/>'
        )

    arrow(y + 158)
    y += 214
    stages = [
        ("Guard", "every response: block, captcha, empty"),
        ("Check", "every record, and the batch vs history"),
        ("Clean", "fix a value, or flag it; never guess"),
        ("Meter", "bytes and cost per 1,000 usable records"),
        ("Gate", "publish on pass; on hold, keep the last good"),
    ]
    c.add(c.card(PAD, y, W - 2 * PAD, 96 + len(stages) * 92, fill=k.CARD))
    c.add(c.text(PAD + 30, y + 58, "scrapewatch", size=36, weight=800, fill=k.ACCENT, heading=True))
    for i, (name, what) in enumerate(stages):
        sy = y + 84 + i * 92
        lit = c.appear(0.4 + i * 1.0, fade=0.3)
        c.add(
            f'<rect x="{PAD + 24}" y="{sy}" width="{W - 2 * PAD - 48}" height="78" rx="12" '
            f'fill="{k.CANVAS}" stroke="{k.BORDER}" stroke-width="2"/>'
        )
        c.add(c.text(PAD + 48, sy + 50, name, size=30, weight=800, fill=k.HEAD, bg=k.CANVAS))
        c.add(c.text(PAD + 170, sy + 50, what, size=30, fill=k.BODY, bg=k.CANVAS))
        c.group(
            [
                f'<rect x="{PAD + 24}" y="{sy}" width="{W - 2 * PAD - 48}" height="78" rx="12" '
                f'fill="{k.GOOD_TINT}" stroke="{k.GOOD}" stroke-width="3"/>',
                c.text(PAD + 48, sy + 50, name, size=30, weight=800, fill=k.ACCENT, bg=k.GOOD_TINT),
                c.text(PAD + 170, sy + 50, what, size=30, fill=k.HEAD, bg=k.GOOD_TINT),
            ],
            lit,
        )
    y += 96 + len(stages) * 92
    arrow(y + 8)
    y += 64
    outs = [
        ("sqlite", "#003B57", "History in one SQLite file"),
        ("pydantic", "#E92063", "JSON summary and HTML report"),
        (None, None, "Exit codes: 0 pass · 1 warn · 2 hold · 3 error"),
        (None, None, "Alerts: webhook, Slack, Telegram, email"),
    ]
    c.add(c.card(PAD, y, W - 2 * PAD, 40 + len(outs) * 62))
    for i, (logo, colour, label) in enumerate(outs):
        oy = y + 30 + i * 62
        if logo and colour:
            c.add(_logo(logo, PAD + 30, oy, 36, colour))
        c.add(c.text(PAD + 84, oy + 30, label, size=30, fill=k.BODY))
    c.height = y + 40 + len(outs) * 62 + PAD
    c.title = "How scrapewatch sits between a scraper and its output"
    c.desc = (
        "A scraper written with httpx, requests, Playwright, Scrapy or Crawlee (or any language "
        "through the CLI) sends its responses and records to scrapewatch, which guards every "
        "response, checks every record and the batch against history, cleans values (fix or "
        "flag), meters bytes and cost per 1,000 usable records, and gates the output: published "
        "on pass, the last good output kept on hold. It writes history to SQLite, a JSON "
        "summary and an HTML report, exits 0, 1, 2 or 3 (pass, warn, hold, error), "
        "and can send alerts."
    )
    return c.render(), c.desc


# --- report screenshot and social preview ------------------------------------------------
def held_report() -> Path:
    bad = held()["runs"][3]
    return HELD / str(bad["report"])


def report_png(out: Path) -> None:
    from PIL import Image

    report = held_report()
    with browser() as b, tempfile.TemporaryDirectory() as tmp:
        page = b.new_context(
            viewport={"width": 1040, "height": 1200}, device_scale_factor=2, color_scheme="light"
        ).new_page()
        page.goto(report.as_uri())
        raw = Path(tmp) / "raw.png"
        page.screenshot(path=str(raw), clip={"x": 0, "y": 0, "width": 1040, "height": 1200})
        shot = Image.open(raw).convert("RGB")
    pad, border, radius = 64, 4, 28
    w, h = shot.width + 2 * pad, shot.height + 2 * pad
    canvas = Image.new("RGB", (w, h), k.CANVAS)
    from PIL import ImageDraw

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        (pad - border, pad - border, pad + shot.width + border - 1, pad + shot.height + border - 1),
        radius=radius,
        fill=k.BORDER,
    )
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, shot.width - 1, shot.height - 1), radius=radius - border, fill=255
    )
    canvas.paste(shot, (pad, pad), mask)
    canvas.save(out, optimize=True)


def social_svg() -> str:
    data = held()
    bad, good = data["runs"][3], data["runs"][2]
    c = k.Canvas(1280, 640, title="scrapewatch", desc="", duration=6.0)
    c.add(
        c.text(80, 170, "scrapewatch", size=96, weight=800, fill=k.HEAD, bg=k.CANVAS, heading=True)
    )
    for i, line in enumerate(
        (
            "Checks every scraper run: catches pages that",
            "look like success, holds bad data,",
            "and shows the cost per usable record.",
        )
    ):
        c.add(c.text(80, 260 + i * 56, line, size=40, weight=500, fill=k.BODY, bg=k.CANVAS))
    c.add(c.card(80, 450, 1120, 110))
    c.add(f'<rect x="80" y="450" width="10" height="110" rx="5" fill="{k.CHANGE}"/>')
    c.add(
        c.text(
            120,
            518,
            f"Real run, {day(bad['started_at'])}: {bad['usable_records']} records,"
            f" not {good['usable_records']}. Held; good file kept.",
            size=32,
            weight=700,
            fill=k.HEAD,
        )
    )
    c.desc = "scrapewatch: checks every scraper run."
    return c.render()


def social_png(out: Path) -> None:
    with browser() as b, tempfile.TemporaryDirectory() as tmp:
        svg = Path(tmp) / "s.svg"
        svg.write_text(social_svg(), "utf-8")
        page = b.new_context(viewport={"width": 1280, "height": 640}).new_page()
        page.goto(svg.as_uri())
        page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": 1280, "height": 640})


def main() -> int:
    IMAGES.mkdir(parents=True, exist_ok=True)
    alts: dict[str, str] = {}
    for name, fn in (("hero", hero), ("terminal", terminal), ("pipeline", pipeline)):
        svg, desc = fn()
        (IMAGES / f"{name}.svg").write_text(svg, "utf-8")
        alts[name] = desc
        print(f"docs/images/{name}.svg  {len(svg.encode()) / 1024:.0f} KiB")
    report_png(IMAGES / "report.png")
    print(f"docs/images/report.png  from {held_report().relative_to(ROOT)}")
    social_png(ASSETS / "social-preview.png")
    print("assets/social-preview.png")
    for name, text in alts.items():  # the README's alt text is the SVG's own description
        print(f"\n{name}: {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
