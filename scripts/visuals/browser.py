"""Headless Chromium helpers for the visuals: screenshots of SVGs, pages and frames.

Uses the locked Playwright. Set ``PW_CHROMIUM_PATH`` to a Chromium binary when the bundled
browser build is not installed (the development sandbox: /opt/pw-browsers/chromium).
"""

from __future__ import annotations

import base64
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, sync_playwright


@contextmanager
def browser() -> Iterator[Browser]:
    launch: dict[str, Any] = {}
    if "PW_CHROMIUM_PATH" in os.environ:
        launch["executable_path"] = os.environ["PW_CHROMIUM_PATH"]
    with sync_playwright() as p:
        b = p.chromium.launch(**launch)
        try:
            yield b
        finally:
            b.close()


def svg_page(
    b: Browser,
    svg: Path,
    *,
    width: int,
    page_bg: str = "#F3F8F7",
    reduced_motion: bool = False,
    scale: float = 1,
) -> Page:
    """A page showing ``svg`` as an <img> at ``width`` CSS px on a ``page_bg`` background."""
    context = b.new_context(
        viewport={"width": width + 32, "height": 400},
        device_scale_factor=scale,
        reduced_motion="reduce" if reduced_motion else "no-preference",
    )
    page = context.new_page()
    page.set_content(
        f"<!doctype html><html><body style='margin:0;padding:16px;background:{page_bg}'>"
        f"<img id='v' src='data:image/svg+xml;base64,"
        + base64.b64encode(svg.read_bytes()).decode()
        + f"' style='display:block;width:{width}px;height:auto'></body></html>"
    )
    page.wait_for_function("document.getElementById('v').complete")
    return page


def inline_svg_page(
    b: Browser, svg: Path, *, width: int, reduced_motion: bool, scale: float = 1
) -> Page:
    """The SVG inlined in a page, so its animations can be read and paused from script."""
    context = b.new_context(
        viewport={"width": width, "height": 400},
        device_scale_factor=scale,
        reduced_motion="reduce" if reduced_motion else "no-preference",
    )
    page = context.new_page()
    style = f'<svg style="width:{width}px;height:auto" '
    markup = svg.read_text("utf-8").replace("<svg ", style, 1)
    page.set_content(f"<!doctype html><html><body style='margin:0'>{markup}</body></html>")
    page.evaluate("document.fonts.ready")
    return page


def seek(page: Page, seconds: float) -> None:
    """Pause every CSS animation of the page at ``seconds`` into its loop."""
    page.evaluate(
        "(t) => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t * 1000; })",
        seconds,
    )


def shot(page: Page, out: Path, selector: str = "svg, #v") -> None:
    page.locator(selector).first.screenshot(path=str(out))
