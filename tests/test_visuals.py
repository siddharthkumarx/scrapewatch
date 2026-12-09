"""The README visuals follow the canvas rule (docs/maintainers.md) and show real runs.

Every PNG has the canvas colour #F3F8F7 on all four edges; every visual SVG starts with a
full-size #F3F8F7 rect, stays under 1 MB, embeds its fonts, loads nothing from outside, uses
text of at least 30 px (headings 36 px) with contrast of at least 4.5:1, loops in 6 to 10 s
with the last frame held at least 2 s, and shows its final frame under reduced motion.
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CANVAS = (0xF3, 0xF8, 0xF7)
SVG_NS = "{http://www.w3.org/2000/svg}"
VISUAL_SVGS = sorted(
    p for d in ("docs/images", "assets", "proof") for p in (ROOT / d).glob("*.svg") if p.is_file()
)
PUBLIC_DIRS = ("docs", "assets", "recipes", ".github")
PNGS = sorted(
    {*ROOT.glob("*.png"), *(p for d in PUBLIC_DIRS for p in (ROOT / d).rglob("*.png"))}
    - {p for d in PUBLIC_DIRS for p in (ROOT / d).rglob("*.png") if "src" in p.parts}
)


def _ids(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def _contrast(fg: str, bg: str) -> float:
    def lum(h: str) -> float:
        out = []
        for i in (1, 3, 5):
            c = int(h[i : i + 2], 16) / 255
            out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]

    a, b = sorted((lum(fg), lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_the_visuals_exist() -> None:
    names = {_ids(p) for p in VISUAL_SVGS + PNGS}
    for name in (
        "docs/images/hero.svg",
        "docs/images/terminal.svg",
        "docs/images/pipeline.svg",
        "docs/images/report.png",
        "assets/social-preview.png",
        "proof/trend.svg",
    ):
        assert name in names, name


@pytest.mark.parametrize("path", PNGS, ids=_ids)
def test_png_edges_are_the_canvas_colour(path: Path) -> None:
    pil_image = pytest.importorskip("PIL.Image")

    with pil_image.open(path) as opened:
        img = opened.convert("RGB")
    w, h = img.size
    xs = range(0, w, max(1, w // 200))
    ys = range(0, h, max(1, h // 200))
    edge = [(x, 0) for x in xs] + [(x, h - 1) for x in xs]
    edge += [(0, y) for y in ys] + [(w - 1, y) for y in ys]
    wrong = [(x, y, img.getpixel((x, y))) for x, y in edge if img.getpixel((x, y)) != CANVAS]
    assert not wrong, f"{len(wrong)} edge pixels are not #F3F8F7, first {wrong[:3]}"
    assert path.stat().st_size < 1 << 20


def test_social_preview_size() -> None:
    pil_image = pytest.importorskip("PIL.Image")

    with pil_image.open(ROOT / "assets" / "social-preview.png") as img:
        assert img.size == (1280, 640)


def test_report_png_is_2x() -> None:
    pil_image = pytest.importorskip("PIL.Image")

    with pil_image.open(ROOT / "docs" / "images" / "report.png") as img:
        assert img.width >= 2000  # a page about 1,000 CSS px wide, at device scale 2


@pytest.mark.parametrize("path", VISUAL_SVGS, ids=_ids)
def test_svg_canvas_size_fonts_and_links(path: Path) -> None:
    raw = path.read_text("utf-8")
    assert len(raw.encode()) < 1 << 20
    root = ET.fromstring(raw)
    assert root.get("viewBox", "").split()[2] == "1000"
    first_rect = next(el for el in root.iter() if el.tag == f"{SVG_NS}rect")
    assert first_rect.get("fill", "").upper() == "#F3F8F7"
    assert first_rect.get("width") == root.get("viewBox", "").split()[2]
    assert "<script" not in raw
    assert "foreignObject" not in raw
    assert "@import" not in raw
    for url in re.findall(r"url\(([^)]*)\)", raw):
        assert url.startswith(("data:", "#")), url
    for attr in re.findall(r'(?:href|src)="([^"]*)"', raw):
        assert attr.startswith(("data:", "#")), attr
    families = set(re.findall(r"font-family:'([^']+)'", raw))
    assert families <= {"Plus Jakarta Sans", "IBM Plex Mono"}, families
    assert "@font-face" in raw


@pytest.mark.parametrize("path", VISUAL_SVGS, ids=_ids)
def test_svg_text_size_and_contrast(path: Path) -> None:
    root = ET.parse(path).getroot()
    texts = [el for el in root.iter() if el.tag == f"{SVG_NS}text"]
    assert texts
    for el in texts:
        size = float(el.get("font-size", "0"))
        floor = 36 if el.get("data-heading") else 30
        assert size >= floor, (el.text, size)
        fill, bg = el.get("fill", ""), el.get("data-bg", "")
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", fill), (el.text, fill)
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", bg), (el.text, bg)
        assert _contrast(fill, bg) >= 4.5, (el.text, fill, bg)
    assert any(el.get("data-heading") for el in texts) or "terminal" in path.name


@pytest.mark.parametrize("path", VISUAL_SVGS, ids=_ids)
def test_svg_loop_and_final_frame_hold(path: Path) -> None:
    raw = path.read_text("utf-8")
    loop = float(ET.fromstring(raw).get("data-loop-seconds", "0"))
    assert 6 <= loop <= 10
    media = raw.split("@media (prefers-reduced-motion: no-preference){", 1)
    assert len(media) == 2, "animations must live in the no-preference media query"
    assert "@keyframes" not in media[0]
    for frames in re.findall(r"@keyframes \w+\{(.*?)\}\}", raw):
        stops = [float(x) for x in re.findall(r"([\d.]+)%\{", frames)]
        last_change = stops[-2] if len(stops) > 1 else 0.0
        assert last_change <= (loop - 2) / loop * 100 + 1e-6, (path.name, stops)
    for dur in re.findall(r"animation:\w+ ([\d.]+)s", raw):
        assert float(dur) == loop


STATE_JS = """() => [...document.querySelectorAll('svg *')].map(el => {
  const cs = getComputedStyle(el);
  return [el.tagName, el.getAttribute('class') || '', cs.opacity, cs.transform, cs.visibility];
})"""


@pytest.mark.extras
@pytest.mark.parametrize("path", VISUAL_SVGS, ids=lambda p: f"playwright-{p.stem}")
def test_svg_reduced_motion_shows_the_final_frame(path: Path) -> None:
    """Under reduced motion nothing moves, and every element looks as at the end of the loop.

    Compared element by element (computed opacity, transform and visibility), not by pixels:
    text in an animated layer is anti-aliased differently from text in a still one, and by
    how much depends on the Chromium build.
    """
    sync_api = pytest.importorskip("playwright.sync_api")
    raw = path.read_text("utf-8")
    loop = float(ET.fromstring(raw).get("data-loop-seconds", "0"))
    html = f"<!doctype html><html><body style='margin:0'>{raw}</body></html>"
    launch = {}
    if os.environ.get("PW_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PW_CHROMIUM_PATH"]
    states = {}
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch(**launch)
        try:
            for mode in ("reduce", "no-preference"):
                page = browser.new_context(reduced_motion=mode).new_page()
                page.set_content(html)
                count = page.evaluate("document.getAnimations().length")
                if mode == "reduce":
                    assert count == 0
                else:
                    assert count > 0
                    page.evaluate(
                        "(t) => document.getAnimations().forEach(a => {"
                        " a.pause(); a.currentTime = t; })",
                        (loop - 0.05) * 1000,
                    )
                states[mode] = page.evaluate(STATE_JS)
        finally:
            browser.close()
    assert len(states["reduce"]) == len(states["no-preference"])
    differ = [
        (still, moving)
        for still, moving in zip(states["reduce"], states["no-preference"], strict=True)
        if still != moving
    ]
    assert not differ, differ[:3]
    assert any(float(s[2]) == 1.0 for s in states["reduce"] if s[1])
