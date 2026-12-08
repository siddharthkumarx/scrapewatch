"""Shared pieces for the README visuals: palette, embedded fonts, text, cards and animation.

Rules every visual follows (docs/maintainers.md "Canvas rule", docs/decisions.md D26):

* the first element is a full-size rect in the canvas colour #F3F8F7: never white, never
  dark, never transparent;
* 1000-px-wide viewBox; headings at least 36 px, every other text at least 30 px; every
  text carries ``data-bg`` (the colour behind it) so a test can check contrast >= 4.5:1;
* no external fonts or scripts: fonts are subset and embedded as base64 WOFF2;
* CSS animation only, one loop of 6 to 10 s whose last frame is held at least 2 s. The
  default style of every element IS the final frame; the animation lives in
  ``@media (prefers-reduced-motion: no-preference)``, so reduced motion shows the final frame.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "src" / "fonts"
ICONS = ROOT / "assets" / "src" / "icons"

CANVAS = "#F3F8F7"
CARD = "#FFFFFF"
BORDER = "#E2EAE8"
HEAD = "#0B1416"
BODY = "#3D4B49"
MUTED = "#5F716E"
ACCENT = "#0B7468"
GOOD = "#0E8A7D"
CHANGE = "#D98E14"
# Tints for badges and highlighted rows (text on them stays HEAD or BODY).
GOOD_TINT = "#E3F3F0"
CHANGE_TINT = "#FBEFD9"
RADIUS = 14

SANS = "Plus Jakarta Sans"
MONO = "IBM Plex Mono"
FONT_FILES = {
    (SANS, 500): "plus-jakarta-sans-latin-500-normal.woff2",
    (SANS, 700): "plus-jakarta-sans-latin-700-normal.woff2",
    (SANS, 800): "plus-jakarta-sans-latin-800-normal.woff2",
    (MONO, 400): "IBMPlexMono-Regular.ttf",
    (MONO, 600): "IBMPlexMono-SemiBold.ttf",
}
MIN_TEXT = 30
MIN_HEADING = 36
MONO_ADVANCE = 0.6  # IBM Plex Mono advance width, em


def esc(text: str) -> str:
    return escape(text, {'"': "&quot;"})


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = out
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio of two #RRGGBB colours."""
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


@cache
def _subset_woff2(path: Path, text: str) -> bytes:
    font = TTFont(path, recalcTimestamp=False)  # byte-stable output across runs
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["kern", "liga"]
    options.hinting = False
    options.name_IDs = [0, 1, 2]
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text + " ")
    subsetter.subset(font)
    out = io.BytesIO()
    font.flavor = "woff2"
    font.save(out)
    return out.getvalue()


def font_css(used: dict[tuple[str, int], str]) -> str:
    """@font-face rules holding only the glyphs each family and weight uses."""
    rules = []
    for (family, weight), text in sorted(used.items()):
        if not text:
            continue
        data = _subset_woff2(FONTS / FONT_FILES[(family, weight)], "".join(sorted(set(text))))
        b64 = base64.b64encode(data).decode("ascii")
        rules.append(
            f"@font-face{{font-family:'{family}';font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2');}}"
        )
    return "".join(rules)


def icon_path(name: str) -> str:
    """The path data of a Simple Icons logo (24 x 24 viewBox)."""
    text = (ICONS / f"{name}.svg").read_text("utf-8")
    start = text.index(' d="') + 4
    return text[start : text.index('"', start)]


@dataclass
class Canvas:
    """Collects SVG elements, the glyphs each font needs, and per-element animations."""

    width: int
    height: int
    title: str
    desc: str
    duration: float = 9.0
    body: list[str] = field(default_factory=list)
    used: dict[tuple[str, int], str] = field(default_factory=dict)
    keyframes: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    statics: list[str] = field(default_factory=list)  # default (= final-frame) styles
    _n: int = 0

    # --- animation ---------------------------------------------------------------------
    def anim(self, frames: list[tuple[float, str]]) -> str:
        """A class whose animation passes through ``frames`` (time in s, CSS declarations).

        The last frame must be the element's default (final) style; it is held to the end of
        the loop.
        """
        self._n += 1
        name = f"a{self._n}"
        steps = [
            f"{max(0.0, min(100.0, t / self.duration * 100)):.2f}%{{{css}}}" for t, css in frames
        ]
        steps.append(f"100%{{{frames[-1][1]}}}")
        self.keyframes.append(f"@keyframes {name}{{{''.join(steps)}}}")
        self.rules.append(f".{name}{{animation:{name} {self.duration}s linear infinite both}}")
        self.statics.append(f".{name}{{{frames[-1][1]}}}")
        return name

    def appear(self, at: float, fade: float = 0.3) -> str:
        """Hidden until ``at`` seconds, then fades in and stays."""
        return self.anim([(0, "opacity:0"), (at, "opacity:0"), (at + fade, "opacity:1")])

    def vanish(self, at: float, fade: float = 0.3) -> str:
        """Visible, then fades out at ``at`` seconds and stays hidden (the final frame)."""
        return self.anim([(0, "opacity:1"), (at, "opacity:1"), (at + fade, "opacity:0")])

    def window(self, start: float, end: float, fade: float = 0.3) -> str:
        """Visible only between ``start`` and ``end``; hidden in the final frame."""
        return self.anim(
            [
                (0, "opacity:0"),
                (start, "opacity:0"),
                (start + fade, "opacity:1"),
                (end, "opacity:1"),
                (end + fade, "opacity:0"),
            ]
        )

    # --- drawing -----------------------------------------------------------------------
    def add(self, element: str) -> None:
        self.body.append(element)

    def group(self, elements: list[str], cls: str | None = None) -> None:
        attr = f' class="{cls}"' if cls else ""
        self.body.append(f"<g{attr}>" + "".join(elements) + "</g>")

    def text(
        self,
        x: float,
        y: float,
        content: str,
        *,
        size: int = MIN_TEXT,
        weight: int = 500,
        fill: str = BODY,
        bg: str = CARD,
        mono: bool = False,
        anchor: str = "start",
        heading: bool = False,
        cls: str | None = None,
    ) -> str:
        """One line of text; checks size and contrast at build time."""
        floor = MIN_HEADING if heading else MIN_TEXT
        if size < floor:
            raise ValueError(f"text {content!r} is {size} px, below {floor}")
        ratio = contrast(fill, bg)
        if ratio < 4.5:
            raise ValueError(f"text {content!r}: contrast {ratio:.2f} < 4.5 ({fill} on {bg})")
        family = MONO if mono else SANS
        self.used[(family, weight)] = self.used.get((family, weight), "") + content
        classes = " ".join(c for c in ("m" if mono else "", cls or "") if c)
        extra = ' data-heading="1"' if heading else ""
        extra += f' class="{classes}"' if classes else ""
        return (
            f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" data-bg="{bg}" text-anchor="{anchor}"{extra}>{esc(content)}</text>'
        )

    def card(self, x: float, y: float, w: float, h: float, *, fill: str = CARD) -> str:
        return (
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{RADIUS}" '
            f'fill="{fill}" stroke="{BORDER}" stroke-width="2"/>'
        )

    def render(self) -> str:
        css = [
            font_css(self.used),
            f"text{{font-family:'{SANS}',sans-serif}}",
            f".m{{font-family:'{MONO}',monospace;white-space:pre}}",
            *self.statics,
        ]
        if self.keyframes:
            css.append(
                "@media (prefers-reduced-motion: no-preference){"
                + "".join(self.keyframes)
                + "".join(self.rules)
                + "}"
            )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}" role="img" aria-labelledby="t d" '
            f'data-loop-seconds="{self.duration:g}">\n'
            f'<rect width="{self.width}" height="{self.height}" fill="{CANVAS}"/>\n'
            f'<title id="t">{esc(self.title)}</title>\n<desc id="d">{esc(self.desc)}</desc>\n'
            f"<style>{''.join(css)}</style>\n" + "\n".join(self.body) + "\n</svg>\n"
        )


def mono_width(text: str, size: int) -> float:
    return len(text) * size * MONO_ADVANCE
